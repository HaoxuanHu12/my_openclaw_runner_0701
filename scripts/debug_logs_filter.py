#!/usr/bin/env python3
import json

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
logs = oc.get('logs', '')

# Show lines around position 47933 where pptx_file_backup appears
lines = logs.split('\n')
char_count = 0
for i, line in enumerate(lines):
    char_count += len(line) + 1  # +1 for newline
    if char_count > 47933 - 500:
        if 'pptx_file_backup' in line or 'skill' in line.lower():
            print(f"Line {i} (chars up to {char_count}):")
            print(f"  {line[:300]}")
            print()
    if char_count > 47933 + 500:
        break

# Also check what lines are around the <SKILL> tags
print("\n=== Lines with <SKILL> ===")
for i, line in enumerate(lines):
    if '<SKILL>' in line or '</SKILL>' in line:
        print(f"Line {i}: ...{line[:200]}...")
        # Show next few lines
        for j in range(1, 3):
            if i+j < len(lines):
                print(f"  +{j}: {lines[i+j][:200]}")
        print()
