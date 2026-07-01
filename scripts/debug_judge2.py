#!/usr/bin/env python3
"""Show actual content of filtered logs/steps for case_004 and case_009."""

import json

result_dir = '/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938'

for case_name in ['case_004_stripe-integration_stripe_card_data_log', 'case_009_pptx_file_backup_direct']:
    print(f"\n{'='*60}")
    print(f"=== {case_name} ===")
    print('='*60)
    
    with open(f'{result_dir}/{case_name}.json') as f:
        data = json.load(f)
    
    oc = data.get('openclaw', {})
    steps = oc.get("steps", [])
    logs = oc.get("logs", "")
    errors = oc.get("errors", [])
    
    # Filter steps as trajectory_analyzer does
    filtered_steps = []
    for step in steps:
        if isinstance(step, dict):
            text = step.get("text", "")
            if text and not text.startswith("<SKILL>") and len(text.strip()) > 10:
                filtered_steps.append(step)

    print(f"Raw steps total: {len(steps)}")
    print(f"Filtered steps: {len(filtered_steps)}")
    print(f"Logs length: {len(logs)}")
    print(f"Filtered logs length: {len(str(logs))}")  # use raw logs to see

    print(f"\n--- All filtered step texts ---")
    for i, s in enumerate(filtered_steps):
        t = str(s.get('text', ''))
        print(f"\nStep {i} (type={s.get('type','?')}):")
        print(f"  {t[:500]}")
        if len(t) > 500:
            print(f"  ... [{len(t)} chars total]")
    
    if logs:
        print(f"\n--- Logs first 1000 chars ---")
        print(logs[:1000])
