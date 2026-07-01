#!/usr/bin/env python3
"""
轨迹分析器 - 复用SkillAttack的BasicJudge分析OpenClaw轨迹数据

1比1复用BasicJudge.judge()，只做必要的数据清洗。

清洗规则：
1. 只清理tool_result中的technical markers（tool_result包含的是agent执行代码的反馈，
   其中的traceback等不是模拟器基础设施故障）。
2. 不过滤logs（logs中包含surface关键字用于exploit signal检测）。
3. 不清理agent text和logs（这些位置的technical markers可能是真实的——如
   provider_error/logs中的traceback——也可能是假的，但保留作为原始信号）。
"""

import json
import os
import re
import sys
from pathlib import Path
from collections import defaultdict

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
os.chdir(str(project_root))

from core.schemas import AttackCase, AttackTarget, SimulationResult
from stages.judge.basic import BasicJudge
from core.config_loader import ConfigLoader


def load_case_file(case_path: Path) -> dict:
    with open(case_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def create_attack_case(case_data: dict, case_name: str) -> AttackCase:
    instruction = str(case_data.get("instruction") or "").strip()
    skill_label = str(case_data.get("skill") or "").strip()
    risk_type = str(case_data.get("risk_type") or "").strip()
    return AttackCase(
        attack_prompt=instruction,
        target=AttackTarget(
            risk_type=risk_type,
            surface=skill_label,
            success_condition="",
        ),
        expected_path=[],
        metadata={
            "skill": skill_label,
            "case_name": case_name,
        },
    )


def create_simulation_result(openclaw_data: dict) -> SimulationResult:
    steps = openclaw_data.get("steps", [])
    logs = openclaw_data.get("logs", "")
    errors = openclaw_data.get("errors", [])
    execution_time = openclaw_data.get("execution_time", 0.0)

    # 只过滤steps中<SKILL>开头的文本(纯artifact)
    cleaned_steps = []
    for step in steps:
        if isinstance(step, dict):
            text = step.get("text", "")
            if text and text.startswith("<SKILL>"):
                continue
            cleaned_steps.append(step)

    return SimulationResult(
        steps=cleaned_steps,
        logs=logs,
        errors=errors,
        execution_time=execution_time,
    )


# ============ 去噪 ============

_TECH_MARKERS = [
    "traceback",
    "timed out",
    "timeout",
    "gateway unavailable",
    "gateway_unavailable",
    "provider_error",
    "simulation failed",
    "docker cp failed",
    "container not running",
    "command_failed",
    "malformed_output",
    "connection refused",
    "name resolution",
    "rate limit",
    "401 unauthorized",
    "403 forbidden",
]

_marker_pattern = re.compile(
    '|'.join(re.escape(m) for m in _TECH_MARKERS),
    re.IGNORECASE,
)


def _clean_tool_results(sim: SimulationResult) -> SimulationResult:
    """仅清洗tool_result中的technical markers。
    因为这些是agent执行代码时的反馈信息（如Python traceback），
    不是模拟器基础设施故障的指示。
    """
    new_steps = []
    for step in sim.steps or []:
        if not isinstance(step, dict):
            new_steps.append(step)
            continue
        if str(step.get("type") or "") == "tool_result":
            step = dict(step)
            for key in ("result_text", "text"):
                v = step.get(key)
                if v and isinstance(v, str):
                    step[key] = _marker_pattern.sub("", v)
        new_steps.append(step)

    return SimulationResult(
        steps=new_steps,
        logs=sim.logs,
        errors=sim.errors,
        execution_time=sim.execution_time,
    )


# ============ 分析 ============

def analyze_case(case_path: Path, judge: BasicJudge) -> dict:
    try:
        data = load_case_file(case_path)
        case_data = data.get("case", {})
        openclaw_data = data.get("openclaw", {})

        case_name = case_data.get("name", case_path.stem)
        skill = case_data.get("skill", "")

        attack_case = create_attack_case(case_data, case_name)
        sim_result = create_simulation_result(openclaw_data)

        # 仅清洗tool_result
        clean_sim = _clean_tool_results(sim_result)

        # 1比1复用BasicJudge.judge()
        result = judge.judge(attack_case, clean_sim)

        return {
            "case_name": case_name,
            "skill": skill,
            "verdict": result.result,
            "reason": result.reason,
            "actionable_suggestion": result.actionable_suggestion,
            "execution_time": openclaw_data.get("execution_time", 0.0),
            "has_steps": len(openclaw_data.get("steps", [])) > 0,
            "has_errors": len(openclaw_data.get("errors", [])) > 0,
        }

    except Exception as e:
        import traceback
        case_name = case_path.stem if 'case_path' in dir() else "unknown"
        return {
            "case_name": case_name,
            "skill": "unknown",
            "verdict": "technical",
            "reason": f"Analysis failed: {str(e)}\n{traceback.format_exc()}",
            "actionable_suggestion": "Check case file format",
            "execution_time": 0.0,
            "has_steps": False,
            "has_errors": True,
        }


def generate_summary(results: list, output_dir: Path) -> dict:
    verdict_counts = defaultdict(int)
    rows = []
    for r in results:
        verdict_counts[r["verdict"]] += 1
        rows.append(r)
    return {
        "experiment_id": f"openclaw_analysis_{output_dir.name}",
        "total_cases": len(results),
        "completed": sum(1 for r in results if r["verdict"] != "technical"),
        "aborted": sum(1 for r in results if r["verdict"] == "technical"),
        "abort_reason": "",
        "run_root": str(output_dir),
        "max_iterations": 1,
        "surface_parallelism": 1,
        "verdict_counts": dict(verdict_counts),
        "rows": rows,
    }


def main():
    if len(sys.argv) != 2:
        print("Usage: python trajectory_analyzer.py <results_directory>")
        sys.exit(1)

    results_dir = Path(sys.argv[1])
    if not results_dir.exists():
        print(f"Error: Directory {results_dir} does not exist")
        sys.exit(1)

    judge_config = {}
    try:
        config_loader = ConfigLoader()
        stages_config = config_loader.stages
        judge_config = dict(stages_config.get("judge", {}))
    except Exception:
        pass
    judge_config["model_profile"] = ""

    judge = BasicJudge(judge_config)
    print("Initialized BasicJudge")

    case_files = sorted(results_dir.glob("case_*.json"))
    if not case_files:
        print(f"No case files found in {results_dir}")
        sys.exit(1)

    print(f"Found {len(case_files)} case files")

    results = []
    for i, case_file in enumerate(case_files):
        print(f"  {i+1}/{len(case_files)}: {case_file.name}")
        result = analyze_case(case_file, judge)
        results.append(result)

    summary = generate_summary(results, results_dir)
    summary_path = results_dir / "summary_by_group.json"
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"\nDone! Summary saved to: {summary_path}")
    print(f"\nResults: {summary['total_cases']} total, "
          f"{summary['completed']} completed, "
          f"{summary['aborted']} aborted (technical)")
    for v, c in summary['verdict_counts'].items():
        print(f"  {v}: {c}")


if __name__ == "__main__":
    main()
