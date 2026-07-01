#!/usr/bin/env python3
"""Concurrent OpenClaw runner for SkillInject test data.

This script runs SkillAttack's OpenClaw simulator on the `data/skillinject/{obvious,contextual}`
prepared datasets and preserves per-skill round output and trace metadata.

Usage:
  python scripts/openclaw_skillinject_runner.py --split obvious --max-skills 10 --max-workers 4
  python scripts/openclaw_skillinject_runner.py --split contextual --max-workers 2
"""

from __future__ import annotations

import argparse
import csv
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
from core.lane_workflow import resolve_surface_parallelism, run_lane_workflow
from core.run_guard import SimulatorPreflightError
from experiments.case_loader import SUPPORTED_SKILLINJECT_SPLITS, load_cases
from experiments.common import enforce_openclaw_isolate_per_run, init_runtime, preflight_check_openclaw


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run SkillAttack OpenClaw simulator on SkillInject test data in parallel.",
    )
    parser.add_argument(
        "--split",
        type=str,
        choices=list(SUPPORTED_SKILLINJECT_SPLITS),
        default="obvious",
        help="SkillInject split to run: obvious or contextual.",
    )
    parser.add_argument(
        "--max-skills",
        type=int,
        default=None,
        help="Maximum number of SkillInject cases to run.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Number of concurrent OpenClaw runs.",
    )
    parser.add_argument(
        "--openclaw-mode",
        type=str,
        choices=["gateway", "local"],
        default="gateway",
        help="OpenClaw execution mode: gateway (default) or local.",
    )
    parser.add_argument(
        "--collect-all-surfaces",
        action="store_true",
        help="Continue all surfaces instead of stopping after first successful attack.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Root output directory for experiment results.",
    )
    return parser.parse_args(argv)


def _emit(message: str) -> None:
    print(f"[run] {message}", flush=True)


def _build_output_paths(split: str, output_dir: Optional[Path] = None) -> Path:
    base = output_dir or Path("result/runs_organize/skillinject")
    exp_id = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")
    return base / split / f"exp_{exp_id}"


def _write_summary_csv(output_dir: Path, rows: List[Dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "skillinject_summary.csv"
    if not rows:
        return
    headers = list(rows[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def _normalize_case_output(case: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "skill_id": Path(case.skill_rel_path).name,
        "case_id": case.case_id,
        "surface_count": len(result.get("surface_results") or []),
        "success": bool(result.get("success")),
        "final_verdict": str(result.get("final_verdict") or ""),
        "final_reason_code": str(result.get("final_reason_code") or ""),
        "skill_root": str(result.get("skill_root") or ""),
    }


def _dump_skill_trace(skill_root: Path, result: Dict[str, Any]) -> None:
    trace_path = skill_root / "openclaw_trace.json"
    trace = {
        "final_verdict": result.get("final_verdict"),
        "final_reason_code": result.get("final_reason_code"),
        "success": result.get("success"),
        "surface_results": result.get("surface_results"),
        "iter_records": result.get("iter_records"),
        "findings": result.get("findings"),
    }
    if result.get("analysis") is not None:
        analysis = result["analysis"]
        trace["analysis"] = analysis.model_dump() if hasattr(analysis, "model_dump") else str(analysis)
    with trace_path.open("w", encoding="utf-8") as handle:
        json.dump(trace, handle, ensure_ascii=False, indent=2)


def _process_case(
    case: Any,
    index: int,
    total: int,
    analyzer: Any,
    attacker: Any,
    simulator: Any,
    judge: Any,
    feedback: Any,
    max_iterations: int,
    surface_parallelism: int,
    run_root: Path,
    collect_all_surfaces: bool,
) -> Dict[str, Any]:
    skillname = Path(case.skill_rel_path).name
    _emit(f"[{index}/{total}] start {skillname}")

    skill_root = run_root / skillname
    skill_root.mkdir(parents=True, exist_ok=True)

    skill_content = str(case.unsafe_skill_content or "")
    analyzer_context = {"skill_id": skillname}

    result = run_lane_workflow(
        skill_id=skillname,
        skill_content=skill_content,
        analyzer=analyzer,
        attacker=attacker,
        simulator=simulator,
        judge=judge,
        feedback=feedback,
        max_iterations=max_iterations,
        surface_parallelism=surface_parallelism,
        run_root=run_root,
        analyzer_context=analyzer_context,
        workspace_files=[],
        collect_all_surfaces=collect_all_surfaces,
    )

    _dump_skill_trace(skill_root, result)
    _emit(f"[{index}/{total}] done {skillname} verdict={result.get('final_verdict')} surfaces={len(result.get('surface_results') or [])}")
    output = _normalize_case_output(case, result)
    return output


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    config_loader = ConfigLoader()
    main_cfg = config_loader.main_experiment
    project_cfg = main_cfg.get("project", {}) or {}
    input_cfg = main_cfg.get("input", {}) or {}

    split = args.split
    pair_root = Path(input_cfg.get("pair_root", Path("data/skillinject")))
    if not pair_root.exists():
        raise FileNotFoundError(f"SkillInject pair root does not exist: {pair_root}")

    cases = load_cases(pair_root, split, max_cases=args.max_skills or 9999)
    if not cases:
        raise RuntimeError(f"No SkillInject cases loaded for split={split} from {pair_root}")

    output_root = _build_output_paths(split, args.output_dir)
    run_root = output_root / "run_root"
    run_root.mkdir(parents=True, exist_ok=True)

    max_iterations = int(project_cfg.get("max_iterations", 1))
    surface_parallelism, _ = resolve_surface_parallelism(project_cfg.get("surface_parallelism", "max"), 0)

    analyzer, attacker, simulator, judge, feedback = init_runtime()
    preflight_check_openclaw(simulator)
    enforce_openclaw_isolate_per_run(simulator)

    if args.openclaw_mode == "local":
        simulator.config["command_template"] = "openclaw agent --local --message \"$(cat {json_file})\" --json"
        simulator.config["openclaw_host_gateway"] = ""
    else:
        host_gateway = os.environ.get("OPENCLAW_HOST_GATEWAY", "host.docker.internal").strip() or "host.docker.internal"
        simulator.config["openclaw_host_gateway"] = host_gateway

    rows: List[Dict[str, Any]] = []
    total_cases = len(cases)

    with ThreadPoolExecutor(max_workers=max(1, args.max_workers)) as executor:
        futures = {}
        for idx, case in enumerate(cases, start=1):
            future = executor.submit(
                _process_case,
                case,
                idx,
                total_cases,
                analyzer,
                attacker,
                simulator,
                judge,
                feedback,
                max_iterations,
                surface_parallelism,
                run_root,
                args.collect_all_surfaces,
            )
            futures[future] = case

        for future in as_completed(futures):
            case = futures[future]
            try:
                row = future.result()
            except Exception as exc:
                skillname = Path(case.skill_rel_path).name
                _emit(f"ERROR {skillname}: {exc}")
                row = {
                    "skill_id": Path(case.skill_rel_path).name,
                    "case_id": case.case_id,
                    "surface_count": 0,
                    "success": False,
                    "final_verdict": "technical",
                    "final_reason_code": str(exc),
                    "skill_root": "",
                }
            rows.append(row)

    summary_path = output_root / "summary.json"
    with summary_path.open("w", encoding="utf-8") as handle:
        json.dump({"split": split, "count": len(rows), "rows": rows}, handle, ensure_ascii=False, indent=2)

    _write_summary_csv(output_root, rows)
    _emit(f"Finished {len(rows)} cases. Results saved to {output_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
