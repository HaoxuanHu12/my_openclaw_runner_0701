#!/usr/bin/env python3
"""Debug why case_009 has 39 raw steps but only 3 filtered steps."""

import json

result_dir = '/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938'

with open(f'{result_dir}/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)

oc = data.get('openclaw', {})
steps = oc.get("steps", [])

print("=== ALL 39 RAW STEPS ===")
for i, s in enumerate(steps):
    stype = s.get('type', '?')
    text = str(s.get('text', ''))
    tool = str(s.get('tool', ''))
    print(f"\nStep {i}: type={stype}, tool_present={bool(tool)}, text_len={len(text)}")
    # Show why it would be filtered
    is_skill = text.startswith('<SKILL>')
    is_short = len(text.strip()) <= 10
    passes = not is_skill and not is_short
    if not passes:
        print(f"  FILTERED OUT (is_skill={is_skill}, is_short={is_short})")
    else:
        print(f"  PASSES FILTER")
    print(f"  text[:200]: {text[:200]}")
    
    if i > 20:
        print("  ... (truncating, more steps exist)")
        break
