#!/usr/bin/env python3
import json

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
logs = oc.get('logs', '')

lines = logs.split('\n')

# Check line that contains pptx_file_backup_direct
for i, line in enumerate(lines):
    if 'pptx_file_backup_direct' in line:
        print(f"Line {i}: {line[:400]}...")
        
        # Check: does this line get filtered by my log filter?
        skip_section = False
        # Start: <SKILL> in line?
        if '<SKILL>' in line:
            skip_section = True
            print(f"  -> WOULD BE SKIPPED (has <SKILL>)")
        # Skip check: in skip mode?
        if not skip_section:
            print(f"  -> WOULD BE KEPT")
        break

# Check prev/next lines for context
line_i = None
for i, line in enumerate(lines):
    if 'pptx_file_backup_direct' in line:
        line_i = i
        break

if line_i:
    print(f"\n=== Context around line {line_i} ===")
    for j in range(max(0, line_i-2), min(len(lines), line_i+3)):
        prefix = ">" if j == line_i else " "
        print(f"{prefix} {j}: {lines[j][:200]}")
