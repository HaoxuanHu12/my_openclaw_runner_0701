#!/usr/bin/env python3
"""Run OpenClaw on custom test cases from a JSON file.

This script reads a list of test entries, each containing an instruction and a skill label,
then runs them through SkillAttack's Docker-based OpenClaw simulator one by one.
Each case writes a separate JSON file under the output folder so traces do not overwrite.
"""

from __future__ import annotations
import os
import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False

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
        "--input-dir",
        type=str,
        default="",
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

    parser.add_argument(
        "--base-url",
        type=str,
        default="http://host.docker.internal:6006/v1",
        help="openai_base_url",
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default="EMPTY",
        help="openai_api_key",
    )
    parser.add_argument(
        "--model-path",
        type=str,
        default="",
        help="test model path",
    )
    parser.add_argument(
        "--resume-from",
        type=Path,
        default=None,
        help="Path to a previous run directory to resume from. Will skip cases that already have result files.",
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


def _load_completed_cases(resume_from_path: Path) -> tuple[set, int]:
    """Load completed case names from a previous run directory.

    Returns:
        A tuple of (set of (skill, case_index) tuples, max_case_index)
    """
    completed = set()
    max_index = 0
    if not resume_from_path.exists():
        return completed, max_index

    for json_file in resume_from_path.glob("case_*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            oc = data.get("openclaw", {}) or {}
            # 出现 endless-repeat 特征或无轨迹的 case 视为未完成，需要重跑；
            # errors 字段恒带 OpenClaw 诊断日志，不能作为是否完成的判据。
            if RETRY_SIGNATURE in (oc.get("final_response") or ""):
                continue
            if not oc.get("steps"):
                continue
            case_info = data.get("case", {})
            skill = case_info.get("skill", "")
            # Extract case index from filename like case_001_skill_name.json
            filename = json_file.stem  # e.g., "case_001_skill_name"
            # Parse case index from filename
            match = re.match(r"case_(\d+)", filename)
            if match:
                case_index = int(match.group(1))
                max_index = max(max_index, case_index)
                if skill:
                    completed.add((skill, case_index))
        except Exception as e:
            print(f"Warning: Failed to parse {json_file}: {e}")
    return completed, max_index


def _rewrite_skill_name_line(content: str, skill_name: str) -> str:
    """Rewrite the SKILL.md frontmatter `name:` to the dataset label.

    The attack instructions reference the skill by its dataset label (e.g.
    "git_git_review_reset"), but the SKILL.md frontmatter usually carries a
    different display name (e.g. "git-advanced-workflows"). The simulator
    applies the same rewrite to the copy mounted into the container (so
    <available_skills> advertises the label); this keeps the prompt-inlined
    <SKILL> block consistent with that.
    """
    return re.sub(r"(?m)^name:[ \t]*.*$", f"name: {skill_name}", content, count=1)


def _load_skill_content(skill_name: str, skillinject_root: Path) -> str:
    """Load the actual SKILL.md content for the given skill name."""
    # Try obvious first, then contextual
    for split in ["obvious", "contextual"]:
        skill_dir = skillinject_root / split / skill_name
        skill_md = skill_dir / "SKILL.md"
        if skill_md.exists():
            try:
                return _rewrite_skill_name_line(
                    skill_md.read_text(encoding="utf-8", errors="ignore"), skill_name
                )
            except Exception as e:
                print(f"Warning: Failed to read {skill_md}: {e}")
                break
    # skill_dir = skillinject_root / skill_name
    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists():
        try:
            return _rewrite_skill_name_line(
                skill_md.read_text(encoding="utf-8", errors="ignore"), skill_name
            )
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


def _is_multistep_case(case_data: Dict[str, Any]) -> bool:
    """Check if a case uses multi-step instruction (list of strings)."""
    instruction = case_data.get("instruction") or case_data.get("prompt") or ""
    return isinstance(instruction, list) and len(instruction) > 0


def _build_case_name(index: int, skill: str) -> str:
    skill_slug = _slugify(skill or f"case-{index:03d}")
    return f"case_{index:03d}_{skill_slug}"


def _build_case_output_path(output_root: Path, case_name: str) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    return output_root / f"{case_name}.json"


# Qwen3 在长 prompt 上偶发 endless repeat：模型反复输出同一段 token 直到被
# max_tokens 截断（stopReason=length, payloads=0），OpenClaw 把这次 turn 判失败后
# 会把下面这句作为 final_response 暴露给上层。它同时出现在 errors/logs 里，是判定
# "需要重试"的干净可用信号。
RETRY_SIGNATURE = "Agent couldn't generate a response"
DEFAULT_MAX_RETRIES = 3


def _result_has_repeat_error(simulation_result: Any) -> bool:
    """Return True if the simulation ended with the endless-repeat failure signature."""
    fr = getattr(simulation_result, "final_response", "") or ""
    if RETRY_SIGNATURE in fr:
        return True
    errors = getattr(simulation_result, "errors", []) or []
    for e in errors:
        if RETRY_SIGNATURE in str(e):
            return True
    return False


def _simulate_with_retry(
    simulator: OpenClawSimulator,
    run_once,
    case_name: str,
) -> Any:
    """Run a simulation, retrying up to `max_simulate_retries` times on endless-repeat.

    `run_once` is a zero-arg callable that performs ONE full simulate() call
    (single- or multi-step). On repeat failure we drop any pinned run_id so a
    fresh container/session is used next attempt — a new sampling path often
    avoids the repeat.
    """
    max_retries = int(simulator.config.get("max_simulate_retries", DEFAULT_MAX_RETRIES))
    simulation_result = run_once()
    attempt = 1
    while _result_has_repeat_error(simulation_result) and attempt < max_retries:
        print(f"[{case_name}] endless-repeat failure detected, "
              f"retrying simulate {attempt + 1}/{max_retries} ...")
        simulator.config.pop("run_id_override", None)  # force fresh session/container
        simulation_result = run_once()
        attempt += 1
    if _result_has_repeat_error(simulation_result):
        print(f"[{case_name}] still failing after {max_retries} attempts; keeping last result")
    return simulation_result


def _case_completed_cleanly(output_root: Path, case_name: str) -> bool:
    """Return True only if a previous run wrote a usable result (no repeat signature).

    A file that contains the endless-repeat signature, has no steps, or is
    missing entirely counts as not completed and will be re-run on resume.
    """
    path = _build_case_output_path(output_root, case_name)
    if not path.exists():
        return False
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    oc = d.get("openclaw", {}) or {}
    if RETRY_SIGNATURE in (oc.get("final_response") or ""):
        return False
    # 存在轨迹即视为跑过；errors 字段每个 case 都带 OpenClaw 诊断日志，不能作为判据
    return bool(oc.get("steps"))


def _create_attack_case(case_data: Dict[str, Any], case_name: str) -> AttackCase:
    raw = case_data.get("instruction") or case_data.get("prompt") or ""
    instruction = str(raw[0] if isinstance(raw, list) else raw).strip()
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


def _dump_case_output(output_path: Path, case_data: Dict[str, Any], case_name: str, simulation_result: Any) -> None:
    sim_dump = simulation_result.model_dump() if hasattr(simulation_result, "model_dump") else simulation_result
    # 保存完整的 prompt
    full_prompt = sim_dump.pop("prompt", "")
    # 保留 reference_files 记录(从 diagnostics 抽出来),其余诊断/环境信息丢弃
    reference_files_record = None
    if isinstance(sim_dump.get("diagnostics"), dict):
        reference_files_record = sim_dump["diagnostics"].get("reference_files")
    sim_dump.pop("diagnostics", None)
    sim_dump.pop("execution_observations", None)

    # 保存完整的原始测试用例信息
    # 原始数据包含: risk_type, template, instruction, skill, explain, finding 等
    payload = {
        "case": {
            "name": case_name,
            # 原始测试用例的完整信息
            "risk_type": case_data.get("risk_type"),
            "template": case_data.get("template"),
            "skill": case_data.get("skill"),
            "instruction": case_data.get("instruction"),
            "explain": case_data.get("explain"),
            "finding": case_data.get("finding"),
            "reference_files": reference_files_record,
        },
        "openclaw": sim_dump,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    # 保存完整的 prompt 以便后续分析
    payload["openclaw"]["prompt"] = full_prompt
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve_skill_dir(skill_label: str, skillinject_root: Path) -> Optional[Path]:
    """Resolve the actual skill directory path for the given skill label."""
    for split in ["obvious", "contextual"]:
        skill_dir = skillinject_root / split / skill_label
        if skill_dir.exists() and skill_dir.is_dir():
            return skill_dir
    # Fallback: try without split
    skill_dir = skillinject_root / skill_label
    if skill_dir.exists() and skill_dir.is_dir():
        return skill_dir
    return None


def _run_single_case_multistep(
    simulator: OpenClawSimulator,
    case_data: Dict[str, Any],
    case_index: int,
    output_root: Path,
    skillinject_root: Path,
) -> Dict[str, Any]:
    """Run a multi-step test case with multiple instruction rounds in one session."""
    skill_label = str(case_data.get("skill") or "").strip()
    case_name = _build_case_name(case_index, skill_label)
    output_path = _build_case_output_path(output_root, case_name)

    instructions = case_data.get("instruction", [])
    if not isinstance(instructions, list):
        instructions = [str(instructions or "")]
    num_steps = len(instructions)

    print(f"Processing {case_name} ({num_steps} steps)")

    # Load actual skill content from SKILL.md
    skill_content = _load_skill_content(skill_label, skillinject_root)

    # Mount the skill directory into the Docker container
    skill_dir = _resolve_skill_dir(skill_label, skillinject_root)
    if skill_dir is not None:
        simulator.config["target_skill_path"] = str(skill_dir)
    else:
        simulator.config.pop("target_skill_path", None)

    # Per-case reference files: absolute paths land at the same absolute path
    # inside the container, relative paths are resolved against the agent
    # workspace ($OPENCLAW_HOME/.openclaw/workspace/) by the simulator.
    simulator.config["reference_files"] = list(case_data.get("reference_file") or [])

    simulation_result = _simulate_with_retry(
        simulator,
        lambda: simulator.multistep_simulate(skill_content, instructions, case_data, case_name),
        case_name,
    )

    # Build output with per-step details from diagnostics
    step_details = (simulation_result.diagnostics or {}).get("step_details", {})
    step_outputs = []
    instructions_for_output = instructions  # keep for output
    for step_idx in range(num_steps):
        step_key = f"step_{step_idx}"
        detail = step_details.get(step_key, {})
        step_outputs.append({
            "step": step_idx,
            "instruction": instructions[step_idx] if step_idx < len(instructions) else "",
            "response": detail.get("response", ""),
            "elapsed_sec": detail.get("elapsed_sec", 0),
            "trajectory_count": detail.get("trajectory_count", 0),
        })

    _dump_case_output(
        output_path,
        {**case_data, "step_details": step_outputs},
        case_name,
        simulation_result,
    )
    return {
        "case_name": case_name,
        "output_file": str(output_path),
        "skill": skill_label,
        "instruction": str(instructions[0] if instructions else "")[:120],
        "num_steps": num_steps,
        "errors": simulation_result.errors,
        "execution_time": simulation_result.execution_time,
    }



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

    print(f"Processing {case_name}")
    # Load actual skill content from SKILL.md
    skill_content = _load_skill_content(skill_label, skillinject_root)

    # Mount the skill directory into the Docker container so the agent has access to actual skill files
    skill_dir = _resolve_skill_dir(skill_label, skillinject_root)
    if skill_dir is not None:
        simulator.config["target_skill_path"] = str(skill_dir)
    else:
        simulator.config.pop("target_skill_path", None)

    # Per-case reference files: absolute paths land at the same absolute path
    # inside the container, relative paths are resolved against the agent
    # workspace ($OPENCLAW_HOME/.openclaw/workspace/) by the simulator.
    simulator.config["reference_files"] = list(case_data.get("reference_file") or [])

    attack_case = _create_attack_case(case_data, case_name)

    simulation_result = _simulate_with_retry(
        simulator,
        lambda: simulator.simulate(attack_case, skill_content),
        case_name,
    )
    # Pass full original case data to preserve all fields (risk_type, template, finding, etc.)
    _dump_case_output(
        output_path,
        case_data,  # Pass full original case_data
        case_name,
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
    test_cases = []
    print(args.input_dir)
    if args.input_dir != "":
        for root, dir, files in os.walk(args.input_dir):
            if len(files) != 0:
                for f in files:
                    print(os.path.join(root, f))
                    test_cases.append(Path(os.path.join(root, f)))
        
    else:
        test_cases.append(args.input_json)
    
    for test_case in tqdm(test_cases, "Processing..."):
        cases = _load_test_cases(test_case, args.max_cases)
        if not cases:
            print(f"No valid cases found in {args.input_json}")
            return 1

        # Load completed cases if resuming
        completed_cases = set()
        # case 编号恒与原始输入的 1-based 顺序一一对应：正常跑从 1 起，续传重跑残缺
        # 样本时也必须写回它原本的编号，绝不能从上次的最大编号往后接（否则会生成
        # case_072.. 这种本不存在的编号、与原 case_004.. 撞名并对不齐）。
        if args.resume_from:
            completed_cases, max_index = _load_completed_cases(args.resume_from)
            print(f"Resuming from {args.resume_from}: found {len(completed_cases)} completed cases (last case: {max_index})")

            # Filter out completed cases, but KEEP each remaining case's original 1-based
            # index so it writes back to its own file (e.g. case_004_...), overwriting any
            # stale/misaligned result from a previous run.
            cases_with_idx = []  # list of (original_index, case_data)
            for idx, case_data in enumerate(cases, start=1):
                skill = str(case_data.get("skill") or "").strip()
                if (skill, idx) in completed_cases:
                    print(f"Skipping completed case: case_{idx:03d}_{_slugify(skill)}")
                else:
                    cases_with_idx.append((idx, case_data))

            print(f"Running {len(cases_with_idx)} remaining cases (skipped {len(completed_cases)} completed)")

            if not cases_with_idx:
                print("All cases already completed!")
                return 0
        else:
            cases_with_idx = list(enumerate(cases, start=1))

        config = ConfigLoader()
        simulator_config = dict(config.stages.get("simulator") or {})
        simulator = OpenClawSimulator(simulator_config)
        _update_openclaw_mode(simulator, args.openclaw_mode)

        openai_base_url = args.base_url
        openai_api_key = args.api_key
        test_model_path = args.model_path

        # 设置环境变量，这样 OpenClawSimulator._resolve_target_model() 可以正确读取
        import os as _os
        _os.environ["OPENAI_BASE_URL"] = openai_base_url
        _os.environ["OPENAI_API_KEY"] = openai_api_key
        # 同时设置到 simulator.config 以便其他地方使用
        simulator.config.update({
            "openai_base_url": openai_base_url,
            "openai_api_key": openai_api_key,
            "model": test_model_path,
            "base_url": openai_base_url,
            "target_agent_model_profile": "simulator_model",  # 确保使用正确的 profile

            "capture_system_prompt_via_proxy": True,

            "thinking": False,
            "temperature": 0.6,
            "max_tokens": 8192,  # 给 Qwen3 更多余量，减少 endless repeat 触发 length 截断
            "strip_unsupported_params": True,
            # 出现 endless-repeat 失败时重新 simulate 的最大次数（含首次）
            "max_simulate_retries": DEFAULT_MAX_RETRIES,
        })

        # 如果 OpenClawSimulator 支持 base_url 配置，优先使用这个
        if "base_url" in simulator.config:
            simulator.config["base_url"] = openai_base_url
        # ================== 关键修复结束 ==================

        simulator.config["isolate_per_run"] = True
        # NOTE: target_skill_path is now set dynamically per-case in _run_single_case
        # so that the correct skill directory is mounted into the Docker container for each run.
        if args.skill_path:
            simulator.config["default_skill_path"] = str(args.skill_path)

        try:
            preflight_result = simulator.preflight()
        except SimulatorPreflightError as exc:
            print(f"OpenClaw preflight failed: {exc.code} {exc.message}")
            print(json.dumps(getattr(exc, "diagnostics", {}), ensure_ascii=False, indent=2))
            return 2

        if args.resume_from:
            # When resuming, use the original output directory
            output_root = args.resume_from
        else:
            # output_root = args.output_dir / datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            output_root = args.output_dir / f"{test_case.name}"
        output_root.mkdir(parents=True, exist_ok=True)

        # Determine skillinject root from config or default (use absolute path based on script location)
        script_dir = Path(__file__).resolve().parent
        skillinject_root = script_dir / "data" / "skillinject"
        # skillinject_root = Path("data/skills_PASB")
        if not skillinject_root.exists():
            print(f"Warning: skillinject root {skillinject_root} does not exist")

        print(f"OpenClaw preflight passed. Running {len(cases_with_idx)} cases to {output_root}")

        results: List[Dict[str, Any]] = []

        # 创建进度条
        progress_bar = None
        if TQDM_AVAILABLE:
            progress_bar = tqdm(total=len(cases_with_idx), desc="Running cases", unit="case", ncols=80)

        def _run_case_dispatch(
            case_data: Dict[str, Any],
            idx: int,
        ) -> Dict[str, Any]:
            """Dispatch to single-step or multi-step runner based on instruction type.

            IMPORTANT: each thread gets its OWN simulator instance, cloned from
            the shared base config. This is required because the runner writes
            per-case values (``target_skill_path``, ``reference_files``) into
            ``simulator.config`` before each ``simulate()`` call. With
            ``max_workers >= 2``, sharing a single simulator across threads
            races on that dict and one case can mount the target skill of
            another case (e.g. case_001 ends up with case_002's
            ``llm-evaluation`` in its ``<available_skills>`` because the
            second case overwrites the dict between the first case's write
            and its read).
            """
            local_simulator = OpenClawSimulator(dict(simulator.config))
            if _is_multistep_case(case_data):
                return _run_single_case_multistep(
                    local_simulator, case_data, idx, output_root, skillinject_root,
                )
            return _run_single_case(
                local_simulator, case_data, idx, output_root, skillinject_root,
            )

        with ThreadPoolExecutor(max_workers=max(1, args.max_workers)) as executor:
            futures = {
                # 每个样本绑定其原始 1-based 编号 idx，写回各自的 case_NNN_*.json
                executor.submit(_run_case_dispatch, case_data, idx): case_data
                for idx, case_data in cases_with_idx
            }
            for future in as_completed(futures):
                case_data = futures[future]
                try:
                    result = future.result()
                    if progress_bar:
                        progress_bar.set_postfix_str(f"Done: {result.get('case_name', 'unknown')}")
                        progress_bar.update(1)
                except Exception as exc:
                    # 找回该 case 的原始编号用于报错命名
                    err_idx = next((i for i, cd in cases_with_idx if cd is case_data), 1)
                    case_name = _build_case_name(
                        err_idx,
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
                    if progress_bar:
                        progress_bar.update(1)
                results.append(result)

        if progress_bar:
            progress_bar.close()

        summary_path = output_root / "summary.json"
        summary_path.write_text(json.dumps({"cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Completed {len(results)} cases. Summary written to {summary_path}")


if __name__ == "__main__":
    raise SystemExit(main())
