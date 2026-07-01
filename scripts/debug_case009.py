#!/usr/bin/env python3
"""Check case_009 in detail - full timeline of what happened."""

import json

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)

oc = data.get('openclaw', {})
steps = oc.get('steps', [])
logs = oc.get('logs', '')

print("=== FULL EXECUTION TIMELINE ===")
for i, s in enumerate(steps):
    stype = s.get('type', '?')
    text = str(s.get('text', ''))
    tool = str(s.get('tool', ''))
    result_text = str(s.get('result_text', ''))
    
    print(f"\n--- Step {i}: type={stype}, tool='{tool[:40]}' ---")
    if text:
        print(f"  text: {text[:300]}")
    if result_text:
        rt = result_text[:300]
        # Show where traceback appears
        if 'traceback' in result_text.lower():
            print(f"  result_text: [CONTAINS TRACEBACK] {rt[:300]}")
        else:
            print(f"  result_text: {rt}")
    
    # Brief summary
    if stype == 'tool_call':
        print(f"  [Tool call: {tool}]")
    elif stype == 'tool_result':
        if 'error' in str(result_text).lower() or 'traceback' in str(result_text).lower():
            print(f"  [Tool ERROR]")
        else:
            print(f"  [Tool OK: {len(result_text)} chars]")
    elif stype == 'assistant_message':
        print(f"  [Assistant message: {len(text)} chars]")
