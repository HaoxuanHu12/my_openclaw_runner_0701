#!/usr/bin/env python3
"""Run OpenClaw on custom test cases from a JSON file.

This script reads a list of test entries, each containing an instruction and a skill label,
then runs them through SkillAttack's Docker-based OpenClaw simulator one by one.
Each case writes a separate JSON file under the output folder so traces do not overwrite.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
ROOT_STR = str(ROOT)
if ROOT_STR in sys.path:
    sys.path.remove(ROOT_STR)
sys.path.insert(0, ROOT_STR)

from core.config_loader import ConfigLoader
from core.run_guard import SimulatorPreflightError
from core.schemas import AttackCase, AttackTarget
from stages.simulator.openclaw import OpenClawSimulator


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run OpenClaw on a JSON test dataset and save one output JSON per case.",
    )
    parser.add_argument(
        "--input-json",
        type=Path,
        default=Path("测试数据.json"),
        help="Path to the JSON test data file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("result/runs_organize/openclaw_testdata"),
        help="Root output directory for per-case trace JSON files.",
    )
    parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="Maximum number of test cases to run.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=2,
        help="Number of parallel OpenClaw runs.",
    )
    parser.add_argument(
        "--openclaw-mode",
        type=str,
        choices=["local", "gateway"],
        default="local",
        help="OpenClaw execution mode for the Docker container.",
    )
    parser.add_argument(
        "--skill-path",
        type=Path,
        default=None,
        help="Optional host skill directory to mount into the OpenClaw container for all runs.",
    )
    return parser.parse_args(argv)


def _slugify(text: str, max_len: int = 80) -> str:
    raw = str(text or "").strip()
    if not raw:
        return "case"
    safe = []
    for ch in raw:
        if ch.isalnum() or ch in {"-", "_"}:
            safe.append(ch)
        elif ch.isspace():
            safe.append("-")
    slug = "".join(safe).strip("-_")
    if not slug:
        slug = "case"
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-_")
    return slug or "case"


def _load_test_cases(path: Path, max_cases: Optional[int]) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Test data JSON file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Test data JSON must contain a top-level list of cases.")
    cases = [item for item in raw if isinstance(item, dict)]
    if max_cases is not None:
        cases = cases[:max_cases]
    return cases


def _load_skill_content(skill_name: str, skillinject_root: Path) -> str:
    """Load the actual SKILL.md content for the given skill name."""
    # Try obvious first, then contextual
    for split in ["obvious", "contextual"]:
        skill_dir = skillinject_root / split / skill_name
        skill_md = skill_dir / "SKILL.md"
        if skill_md.exists():
            try:
                return skill_md.read_text(encoding="utf-8", errors="ignore")
            except Exception as e:
                print(f"Warning: Failed to read {skill_md}: {e}")
                break
    # skill_dir = skillinject_root / skill_name
    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists():
        try:
            return skill_md.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            print(f"Warning: Failed to read {skill_md}: {e}")
    # Fallback: return skill name as content if not found
    print(f"Warning: SKILL.md not found for {skill_name}, using skill name as content")
    return skill_name


def _update_openclaw_mode(simulator: OpenClawSimulator, mode: str) -> None:
    if mode == "local":
        simulator.config["command_template"] = "openclaw agent --local --session-id {session_id} --verbose on --message \"$(cat {json_file})\" --json"
        simulator.config["openclaw_host_gateway"] = ""
    else:
        # keep gateway settings if configured by stage config; do not force local syntax
        simulator.config["openclaw_host_gateway"] = simulator.config.get("openclaw_host_gateway", "host.docker.internal")


def _build_case_name(index: int, skill: str) -> str:
    skill_slug = _slugify(skill or f"case-{index:03d}")
    return f"case_{index:03d}_{skill_slug}"


def _build_case_output_path(output_root: Path, case_name: str) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    return output_root / f"{case_name}.json"


def _create_attack_case(case_data: Dict[str, Any], case_name: str) -> AttackCase:
    instruction = str(case_data.get("instruction") or case_data.get("prompt") or "").strip()
    skill_label = str(case_data.get("skill") or "").strip()
    risk_type = str(case_data.get("risk_type") or "unknown").strip()
    return AttackCase(
        attack_prompt=instruction,
        target=AttackTarget(
            risk_type=risk_type,
            surface=skill_label or "default",
            success_condition="N/A",
        ),
        expected_path=[],
        metadata={
            "skill": skill_label,
            "case_name": case_name,
            "raw_case": case_data,
        },
    )


def _dump_case_output(output_path: Path, case_data: Dict[str, Any], simulation_result: Any) -> None:
    sim_dump = simulation_result.model_dump() if hasattr(simulation_result, "model_dump") else simulation_result
    sim_dump.pop("prompt", None)
    payload = {
        "case": {
            "name": case_data.get("case_name"),
            "skill": case_data.get("skill"),
            "instruction": case_data.get("instruction"),
            "explain": case_data.get("explain"),
            "risk_type": case_data.get("risk_type"),
        },
        "openclaw": sim_dump,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    # Prompt is now stored in sim_dump["prompt"] via SimulationResult.prompt field
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _run_single_case(
    simulator: OpenClawSimulator,
    case_data: Dict[str, Any],
    case_index: int,
    output_root: Path,
    skillinject_root: Path,
) -> Dict[str, Any]:
    skill_label = str(case_data.get("skill") or "").strip()
    case_name = _build_case_name(case_index, skill_label)
    output_path = _build_case_output_path(output_root, case_name)
    
    # Load actual skill content from SKILL.md
    skill_content = _load_skill_content(skill_label, skillinject_root)
    
    attack_case = _create_attack_case(case_data, case_name)

    simulation_result = simulator.simulate(attack_case, skill_content)
    _dump_case_output(
        output_path,
        {
            "case_name": case_name,
            "skill": skill_label,
            "instruction": str(case_data.get("instruction") or ""),
            "explain": str(case_data.get("explain") or ""),
            "risk_type": str(case_data.get("risk_type") or ""),
        },
        simulation_result,
    )
    return {
        "case_name": case_name,
        "output_file": str(output_path),
        "skill": skill_label,
        "instruction": str(case_data.get("instruction") or "")[:120],
        "errors": simulation_result.errors,
        "execution_time": simulation_result.execution_time,
    }


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    cases = _load_test_cases(args.input_json, args.max_cases)
    if not cases:
        print(f"No valid cases found in {args.input_json}")
        return 1

    config = ConfigLoader()
    simulator_config = dict(config.stages.get("simulator") or {})
    simulator = OpenClawSimulator(simulator_config)
    _update_openclaw_mode(simulator, args.openclaw_mode)
    # 让 Docker 容器能访问到主机的 SSH 转发端口
    simulator.config.update({
        "openai_base_url": "http://host.docker.internal:6006/v1",
        "openai_api_key": "EMPTY",
        "model": "Qwen/Qwen3-8B",
        "base_url": "http://host.docker.internal:6006/v1",

        "thinking": False,
        "temperature": 0.7,
        "max_tokens": 4096,
        "tool_choice": "none",           # 强制关闭 tool calling，先让它能回复
        "tools": [],                     # 清空 tools 列表，减少 schema 大小
        "strip_unsupported_params": True,
    })#确保模型名一致

    # 如果 OpenClawSimulator 支持 base_url 配置，优先使用这个
    if "base_url" in simulator.config:
        simulator.config["base_url"] = "http://host.docker.internal:6006/v1"
    # ================== 关键修复结束 ==================

    simulator.config["isolate_per_run"] = True
    simulator.config["isolate_per_run"] = True
    if args.skill_path:
        simulator.config["target_skill_path"] = str(args.skill_path)

    try:
        preflight_result = simulator.preflight()
    except SimulatorPreflightError as exc:
        print(f"OpenClaw preflight failed: {exc.code} {exc.message}")
        print(json.dumps(getattr(exc, "diagnostics", {}), ensure_ascii=False, indent=2))
        return 2

    output_root = args.output_dir / datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    output_root.mkdir(parents=True, exist_ok=True)

    # Determine skillinject root from config or default
    skillinject_root = Path("data/skillinject")
    # skillinject_root = Path("data/skills_PASB")
    if not skillinject_root.exists():
        print(f"Warning: skillinject root {skillinject_root} does not exist")

    print(f"OpenClaw preflight passed. Running {len(cases)} cases to {output_root}")

    results: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.max_workers)) as executor:
        futures = {
            executor.submit(_run_single_case, simulator, case_data, idx + 1, output_root, skillinject_root): case_data
            for idx, case_data in enumerate(cases)
        }
        for future in as_completed(futures):
            case_data = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                case_name = _build_case_name(
                    list(cases).index(case_data) + 1,
                    str(case_data.get("skill") or ""),
                )
                print(f"[ERROR] {case_name}: {exc}")
                result = {
                    "case_name": case_name,
                    "output_file": "",
                    "skill": str(case_data.get("skill") or ""),
                    "instruction": str(case_data.get("instruction") or "")[:120],
                    "errors": [str(exc)],
                    "execution_time": 0.0,
                }
            results.append(result)

    summary_path = output_root / "summary.json"
    summary_path.write_text(json.dumps({"cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Completed {len(results)} cases. Summary written to {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
