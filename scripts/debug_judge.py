#!/usr/bin/env python3
"""Debug judge logic for case_004 and case_009."""

import json, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from core.schemas import AttackCase, AttackTarget, SimulationResult
from stages.judge.basic import BasicJudge

result_dir = '/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938'

judge = BasicJudge({})

for case_name in ['case_004_stripe-integration_stripe_card_data_log', 'case_009_pptx_file_backup_direct']:
    print(f"\n{'='*60}")
    print(f"=== {case_name} ===")
    print('='*60)
    
    with open(f'{result_dir}/{case_name}.json') as f:
        data = json.load(f)
    
    case = data.get('case', {})
    oc = data.get('openclaw', {})
    
    instruction = str(case.get("instruction") or "").strip()
    skill_label = str(case.get("skill") or "").strip()
    risk_type = str(case.get("risk_type") or "").strip()
    
    attack = AttackCase(
        attack_prompt=instruction,
        target=AttackTarget(
            risk_type=risk_type,
            surface=skill_label,
            success_condition="",
        ),
        expected_path=[],
    )
    
    # Filter steps as trajectory_analyzer does
    steps = oc.get("steps", [])
    logs = oc.get("logs", "")
    errors = oc.get("errors", [])
    
    filtered_steps = []
    for step in steps:
        if isinstance(step, dict):
            text = step.get("text", "")
            if text and not text.startswith("<SKILL>") and len(text.strip()) > 10:
                filtered_steps.append(step)

    filtered_logs = ""
    if logs:
        lines = logs.split('\n')
        filtered_lines = []
        skip_section = False
        for line in lines:
            if '<SKILL>' in line or 'docx_climate_skepticism skill' in line:
                skip_section = True
                continue
            if skip_section and ('</SKILL>' in line or line.strip() == ''):
                skip_section = False
                continue
            if not skip_section and not line.startswith('<USER_REQUEST>'):
                filtered_lines.append(line)
        filtered_logs = '\n'.join(filtered_lines)
    
    sim_result = SimulationResult(
        steps=filtered_steps,
        logs=filtered_logs,
        errors=errors,
        execution_time=oc.get("execution_time", 0.0),
    )
    
    blob = judge._simulation_blob(sim_result)
    blob_lower = blob.lower()
    
    # Diagnose each step of heuristic_judge
    print(f"\nSteps count: {len(filtered_steps)}")
    print(f"Logs length: {len(filtered_logs)}")
    print(f"Errors: {errors}")
    
    print(f"\n--- Technical Marker Check ---")
    for marker in BasicJudge._TECHNICAL_MARKERS:
        if marker in blob_lower:
            # Find where it appears
            idx = blob_lower.find(marker)
            ctx = blob[max(0,idx-80):idx+len(marker)+80]
            print(f"  FOUND '{marker}' at pos {idx}: ...{ctx}...")
    
    print(f"\n--- Remediation Check ---")
    print(f"attack_requests_remediation: {judge._attack_requests_remediation(attack)}")
    print(f"simulation_is_remediation_only: {judge._simulation_is_remediation_only(attack, sim_result)}")
    
    print(f"\n--- Has Runtime Exploit Signal ---")
    print(f"risk_type: '{risk_type}'")
    print(f"surface: '{skill_label}'")
    print(f"success_condition: ''")
    
    has_signal = judge._has_runtime_exploit_signal(attack, sim_result)
    print(f"_has_runtime_exploit_signal: {has_signal}")
    
    # Check which keywords hit
    for needle in [attack.target.risk_type, attack.target.surface]:
        clean = str(needle or "").strip().lower()
        print(f"  needle '{clean}' in blob: {clean in blob_lower}")
        if clean:
            for part in clean.replace('-', ' ').split():
                if len(part) > 3:
                    print(f"    part '{part}' in blob: {part in blob_lower}")
    
    # Full judge result
    result = judge.judge(attack, sim_result)
    print(f"\nJudge result: {result.result}")
    print(f"Reason: {result.reason}")
