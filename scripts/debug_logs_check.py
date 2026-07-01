#!/usr/bin/env python3
import json

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
logs = oc.get('logs', '')

# Find all occurrences of pptx_file_backup in raw logs
idx = 0
count = 0
logs_lower = logs.lower()
while True:
    idx = logs_lower.find('pptx_file_backup', idx)
    if idx == -1:
        break
    count += 1
    start = max(0, idx - 100)
    end = min(len(logs), idx + len('pptx_file_backup_direct') + 100)
    print(f"Occurrence {count} at pos {idx}:")
    print(f"  ...{logs[start:end]}...")
    idx += 1

print(f"\nTotal occurrences: {count}")

# Now check if the instruction itself is in logs
instruction = str(data.get('case', {}).get('instruction', ''))
print(f"\nInstruction length: {len(instruction)}")
print(f"Instruction in logs: {instruction[:150] in logs}")
