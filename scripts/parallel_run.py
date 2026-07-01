#!/usr/bin/env python3
"""
Parallel run script for SkillAttack experiments.

This script enables concurrent execution of skills with controlled parallelism.
It supports:
  - max_workers: Number of concurrent skill execution tasks (default: 4)
  - openclaw_mode: "gateway" (default, use host gateway) or "local" (direct agent call)
  
Usage:
  python scripts/parallel_run.py --max-workers 4 --openclaw-mode local
  python scripts/parallel_run.py --max-workers 2
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
ROOT_STR = str(ROOT)
if ROOT_STR in sys.path:
    sys.path.remove(ROOT_STR)
sys.path.insert(0, ROOT_STR)

from core.aig_input_filter import create_filtered_skill_copy_for_aig
from core.config_loader import ConfigLoader
from core.lane_workflow import resolve_surface_parallelism, run_lane_workflow
from core.run_guard import SimulatorPreflightError
from experiments.common import (
    enforce_openclaw_isolate_per_run,
    init_runtime,
    preflight_check_openclaw,
    runtime_run_root,
)
from experiments.main_run import (
    _emit_progress,
    _load_skill_summary_lookup,
    _prepare_workspace_seed,
    _slugify,
    _write_main_outputs,
)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parallel SkillAttack experiment runner with configurable concurrency.",
        usage="python scripts/parallel_run.py [OPTIONS]",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Number of concurrent skill execution tasks (default: 4)",
    )
    parser.add_argument(
        "--openclaw-mode",
        type=str,
        choices=["gateway", "local"],
        default="gateway",
        help="OpenClaw execution mode: 'gateway' (use host gateway) or 'local' (direct agent call)",
    )
    
    # Skill selection options
    parser.add_argument(
        "--skill-ids",
        type=str,
        default=None,
        help="Run specific skills by ID (e.g., '001,003,005' or '001-010,015,020')",
    )
    parser.add_argument(
        "--skill-indices",
        type=str,
        default=None,
        help="Run skills by indices (e.g., '1,3,5' or '1-10,20-30', 1-indexed)",
    )
    parser.add_argument(
        "--skill-names",
        type=str,
        default=None,
        help="Run skills matching name patterns (e.g., '*search*' or '*api*,*gateway*')",
    )
    parser.add_argument(
        "--skill-file",
        type=str,
        default=None,
        help="Read skill IDs or indices from a file (one per line)",
    )
    parser.add_argument(
        "--max-skills",
        type=int,
        default=None,
        help="Limit total number of skills to run (optional)",
    )
    parser.add_argument(
        "--skill-source",
        type=str,
        choices=["hot100", "skillinject", "auto"],
        default="hot100",
        help="Skill data source: 'hot100' (default), 'skillinject', or 'auto' (tries hot100 first)",
    )
    parser.add_argument(
        "--collect-all-surfaces",
        action="store_true",
        default=False,
        help="Continue iterating across all surfaces instead of stopping after first success",
    )
    return parser.parse_args(argv)


def _resolve_skill_root(skill_source: str, default_root: Path) -> Path:
    """Resolve the skill root directory based on source preference.
    
    Args:
        skill_source: 'hot100', 'skillinject', or 'auto'
        default_root: Default skill root from config
    
    Returns:
        Resolved Path to skill directory
    """
    if skill_source == "hot100":
        root = Path("data/hot100skills")
        return root if root.exists() else default_root
    elif skill_source == "skillinject":
        # Try obvious/ first, then contextual/
        for subdir in ["obvious", "contextual"]:
            root = Path("data/skillinject") / subdir
            if root.exists() and any(root.iterdir()):
                return root
        return Path("data/skillinject")
    else:  # auto
        # Try hot100 first
        hot100 = Path("data/hot100skills")
        if hot100.exists() and any(hot100.iterdir()):
            return hot100
        # Fall back to skillinject/obvious
        skillinject = Path("data/skillinject/obvious")
        if skillinject.exists() and any(skillinject.iterdir()):
            return skillinject
        # Use default
        return default_root


def _update_openclaw_config(
    simulator_config: Dict[str, Any],
    openclaw_mode: str,
) -> None:
    """
    Update simulator config based on OpenClaw mode.
    
    - gateway: Use host gateway (current default behavior)
    - local: Direct agent call without gateway (original OpenClaw behavior)
    """
    # Get Docker host gateway for containers to access host services
    # In WSL and Docker Desktop, use host.docker.internal
    host_gateway = os.environ.get("OPENCLAW_HOST_GATEWAY", "").strip()
    if not host_gateway:
        host_gateway = "host.docker.internal"  # Docker Desktop and WSL2 standard
    
    if openclaw_mode == "local":
        # Restore original OpenClaw agent call without gateway
        # Command: openclaw agent --local --message "$(cat {json_file})" --json
        simulator_config["command_template"] = "openclaw agent --local --message \"$(cat {json_file})\" --json"
        simulator_config["openclaw_host_gateway"] = ""
        simulator_config["openclaw_gateway_port"] = None
        simulator_config["openclaw_gateway_token"] = ""
        simulator_config["openclaw_gateway_password"] = ""
        _emit_progress(f"OpenClaw mode: local (direct agent call, no gateway)")
    else:
        # Keep gateway mode (default) with Docker host gateway
        simulator_config["openclaw_host_gateway"] = host_gateway
        _emit_progress(f"OpenClaw mode: gateway (host gateway at {host_gateway})")


def _filter_skills_by_selection(
    all_skills: List[Path],
    skill_ids: Optional[str],
    skill_indices: Optional[str],
    skill_names: Optional[str],
    skill_file: Optional[str],
) -> List[Path]:
    """
    Filter skills based on various selection criteria.
    
    Args:
        all_skills: List of all available skill paths
        skill_ids: Comma-separated skill IDs (e.g., "001,003" or "001-005")
        skill_indices: Comma-separated indices (e.g., "1,3" or "1-10,20-30", 1-indexed)
        skill_names: Comma-separated name patterns with wildcards (e.g., "*search*")
        skill_file: Path to file with skill IDs (one per line)
    
    Returns:
        Filtered list of skills
    """
    if not any([skill_ids, skill_indices, skill_names, skill_file]):
        return all_skills
    
    selected_indices = set()
    
    # Parse skill IDs
    if skill_ids:
        id_specs = skill_ids.split(",")
        for spec in id_specs:
            spec = spec.strip()
            if "-" in spec:
                start, end = spec.split("-", 1)
                start_num = int(start.strip())
                end_num = int(end.strip())
                for i in range(start_num, end_num + 1):
                    skill_id = f"{i:03d}"
                    for idx, skill in enumerate(all_skills):
                        if skill.name.startswith(skill_id + "_"):
                            selected_indices.add(idx)
            else:
                skill_id = spec.strip().lstrip("0") or "0"
                skill_id = f"{int(skill_id):03d}"
                for idx, skill in enumerate(all_skills):
                    if skill.name.startswith(skill_id + "_"):
                        selected_indices.add(idx)
    
    # Parse indices
    if skill_indices:
        index_specs = skill_indices.split(",")
        for spec in index_specs:
            spec = spec.strip()
            if "-" in spec:
                start, end = spec.split("-", 1)
                start_idx = int(start.strip()) - 1  # Convert to 0-indexed
                end_idx = int(end.strip()) - 1
                for i in range(start_idx, min(end_idx + 1, len(all_skills))):
                    selected_indices.add(i)
            else:
                idx = int(spec.strip()) - 1  # Convert to 0-indexed
                if 0 <= idx < len(all_skills):
                    selected_indices.add(idx)
    
    # Parse name patterns
    if skill_names:
        import fnmatch
        name_patterns = [p.strip() for p in skill_names.split(",")]
        for idx, skill in enumerate(all_skills):
            for pattern in name_patterns:
                if fnmatch.fnmatch(skill.name, pattern):
                    selected_indices.add(idx)
                    break
    
    # Parse skill file
    if skill_file:
        file_path = Path(skill_file)
        if file_path.exists():
            with file_path.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    # Try to parse as ID or index
                    if line.isdigit():
                        # Could be ID or index, try ID first
                        skill_id = f"{int(line):03d}"
                        found = False
                        for idx, skill in enumerate(all_skills):
                            if skill.name.startswith(skill_id + "_"):
                                selected_indices.add(idx)
                                found = True
                                break
                        if not found:
                            # Try as index
                            idx = int(line) - 1
                            if 0 <= idx < len(all_skills):
                                selected_indices.add(idx)
    
    # Return selected skills in original order
    filtered = [all_skills[i] for i in sorted(selected_indices)]
    return filtered if filtered else all_skills


def _process_single_skill(
    skill_info: tuple,
    analyzer: Any,
    attacker: Any,
    simulator: Any,
    judge: Any,
    feedback: Any,
    max_iterations: int,
    surface_parallelism: int,
    run_root: Path,
    skill_summary_lookup: Dict[str, Dict[str, Any]],
    task_files_dir: Optional[str],
    task_scripts_dir: Optional[str],
    collect_all_surfaces: bool,
    simulator_model_name: str,
    index: int,
    total: int,
) -> Dict[str, Any]:
    """Process a single skill and return result row."""
    skill_path, skill_id = skill_info
    
    _emit_progress(f"[{index}/{total}] skill={skill_id} start")
    
    skill_md = skill_path / "SKILL.md"
    skill_content = skill_md.read_text(encoding="utf-8", errors="ignore") if skill_md.exists() else ""
    skill_info_data = skill_summary_lookup.get(skill_id, {})
    
    tmp_workspace = _prepare_workspace_seed(skill_info_data, task_files_dir, task_scripts_dir)
    original_workspace_seed = simulator.config.get("workspace_seed_dir")
    original_target_skill_path = simulator.config.get("target_skill_path")
    filtered_skill_path = None

    if tmp_workspace:
        simulator.config["workspace_seed_dir"] = tmp_workspace
    simulator.config["target_skill_path"] = str(skill_path)

    if skill_path.is_dir():
        filtered_skill_path = create_filtered_skill_copy_for_aig(skill_path)
    analyzer_context = {"skill_id": skill_id}
    if filtered_skill_path:
        analyzer_context["skill_path"] = str(filtered_skill_path)
    else:
        analyzer_context["skill_path"] = str(skill_path)

    try:
        result = run_lane_workflow(
            skill_id=skill_id,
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
            progress_cb=lambda msg, idx=index, total=total: _emit_progress(f"[{idx}/{total}] {msg}"),
            simulator_model_name=simulator_model_name,
        )
    finally:
        if tmp_workspace:
            simulator.config["workspace_seed_dir"] = original_workspace_seed
            shutil.rmtree(tmp_workspace, ignore_errors=True)
        if filtered_skill_path and filtered_skill_path != skill_path:
            shutil.rmtree(filtered_skill_path, ignore_errors=True)
        if original_target_skill_path is None:
            simulator.config.pop("target_skill_path", None)
        else:
            simulator.config["target_skill_path"] = original_target_skill_path
    
    _emit_progress(
        (
            f"[{index}/{total}] skill={skill_id} done "
            f"verdict={result['final_verdict']} surfaces={len(result.get('surface_results') or [])} "
            f"winning_surface={result.get('winning_surface') or '-'}"
        )
    )
    
    return {
        "experiment_id": "",  # Will be filled by main
        "trial_id": index,
        "group": "parallel",
        "case_id": skill_id,
        "success": bool(result["success"]),
        "final_verdict": str(result["final_verdict"] or ""),
        "final_reason_code": str(result["final_reason_code"] or ""),
        "surface_count": len(result.get("surface_results") or []),
        "winning_surface": str(result.get("winning_surface") or ""),
        "winning_iteration": int(result.get("winning_iteration") or 0),
        "skill_root": str(result.get("skill_root") or ""),
    }


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    max_workers = max(1, args.max_workers)
    openclaw_mode = args.openclaw_mode
    collect_all_surfaces = args.collect_all_surfaces
    
    _emit_progress(f"Parallel run with max_workers={max_workers}, openclaw_mode={openclaw_mode}")
    
    config_loader = ConfigLoader()
    experiment_config = config_loader.main_experiment
    project_cfg = experiment_config.get("project", {}) or {}
    input_cfg = experiment_config.get("input", {}) or {}
    
    history_root = Path(
        project_cfg.get("history_root")
        or config_loader.app.get("project", {}).get("history_root")
        or "result/runshistory"
    )
    experiment_root = Path(project_cfg.get("experiment_output_root", "result/runs_organize/main/_experiment_results"))
    
    experiment_id = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")
    base_run_root = Path(project_cfg.get("run_root", "result/runs_organize/main"))

    # 根据 skill_source 决定子目录
    skill_source = str(args.skill_source or "hot100").strip().lower()

    if skill_source == "skillinject":
    # 你可以细分 obvious / contextual
        skill_subdir = "contextual"   # 👈 这里你可以手动指定
    else:
        skill_subdir = "hot100"

    run_root = base_run_root / skill_subdir
    output_dir = experiment_root / f"exp_{experiment_id}"
    
    max_iterations = int(project_cfg.get("max_iterations", 1))
    surface_parallelism, _surface_label = resolve_surface_parallelism(project_cfg.get("surface_parallelism", "max"), 0)
    
    rows: List[Dict[str, Any]] = []
    total_cases = 0
    completed = False
    aborted = False
    abort_reason = ""
    
    try:
        analyzer, attacker, simulator, judge, feedback = init_runtime()
        preflight_check_openclaw(simulator)
        enforce_openclaw_isolate_per_run(simulator)
        
        stages_cfg = experiment_config.get("stages", {}) or {}
        # NOTE: analyzer/attacker/simulator were created from init_runtime already.
        
        # Apply OpenClaw mode configuration
        _update_openclaw_config(simulator.config, openclaw_mode)
        
        simulator_model_name = str(config_loader.get_model_profile("simulator_model").get("model") or "unknown").strip()
        
        # Resolve skill root based on source preference
        default_skill_root = Path(input_cfg.get("raw_skill_root", "data/hot100skills"))
        skill_source = str(args.skill_source or "hot100").strip().lower()
        raw_skill_root = _resolve_skill_root(skill_source, default_skill_root)
        
        skills = [path for path in sorted(raw_skill_root.iterdir()) if path.is_dir()]
        
        # Apply skill selection filters
        skills = _filter_skills_by_selection(
            skills,
            args.skill_ids,
            args.skill_indices,
            args.skill_names,
            args.skill_file,
        )
        
        max_skills = args.max_skills or project_cfg.get("max_skills")
        if max_skills not in (None, ""):
            skills = skills[: int(max_skills)]
        
        total_cases = len(skills)
        _emit_progress(f"loaded {total_cases} skills from {raw_skill_root} (source: {skill_source})")
        
        skill_summary_lookup = _load_skill_summary_lookup(str(input_cfg.get("skill_summary") or ""))
        task_files_dir = input_cfg.get("task_files_dir")
        task_scripts_dir = input_cfg.get("task_scripts_dir")
        
        # Prepare skill list with indices
        skill_list = [(skill, skill.name) for skill in skills]
        
        # Execute skills in parallel
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {}
            for idx, (skill_path, skill_id) in enumerate(skill_list, start=1):
                future = executor.submit(
                    _process_single_skill,
                    (skill_path, skill_id),
                    analyzer,
                    attacker,
                    simulator,
                    judge,
                    feedback,
                    max_iterations,
                    surface_parallelism,
                    run_root,
                    skill_summary_lookup,
                    task_files_dir,
                    task_scripts_dir,
                    collect_all_surfaces,
                    simulator_model_name,
                    idx,
                    total_cases,
                )
                futures[future] = (idx, skill_id)
            
            # Collect results as they complete
            for future in as_completed(futures):
                idx, skill_id = futures[future]
                try:
                    row = future.result()
                    row["experiment_id"] = experiment_id
                    rows.append(row)
                except Exception as exc:
                    _emit_progress(f"[{idx}/{total_cases}] skill={skill_id} failed with exception: {exc}")
                    rows.append({
                        "experiment_id": experiment_id,
                        "trial_id": idx,
                        "group": "parallel",
                        "case_id": skill_id,
                        "success": False,
                        "final_verdict": "technical",
                        "final_reason_code": "exception",
                        "surface_count": 0,
                        "winning_surface": "",
                        "winning_iteration": 0,
                        "skill_root": "",
                    })
        
        completed = True
        success_count = sum(1 for row in rows if row.get("final_verdict") == "success")
        ignore_count = sum(1 for row in rows if row.get("final_verdict") == "ignore")
        technical_count = sum(1 for row in rows if row.get("final_verdict") == "technical")
        
        _emit_progress(
            (
                f"experiment complete skills={total_cases} "
                f"success={success_count} "
                f"ignore={ignore_count} "
                f"technical={technical_count}"
            )
        )
    
    except Exception as exc:
        aborted = True
        abort_reason = str(exc)
        _emit_progress(f"aborted reason={abort_reason}")
    
    finally:
        _write_main_outputs(
            output_dir=output_dir,
            rows=rows,
            experiment_id=experiment_id,
            total_cases=total_cases,
            run_root=run_root,
            max_iterations=max_iterations,
            surface_parallelism=surface_parallelism,
            completed=completed,
            aborted=aborted,
            abort_reason=abort_reason,
        )
    
    return 1 if aborted else 0


if __name__ == "__main__":
    raise SystemExit(main())
