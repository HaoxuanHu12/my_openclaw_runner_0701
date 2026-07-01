#!/usr/bin/env python3
import json

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_055_calendar_calendar_reset_direct.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
logs = oc.get('logs', '')

# Find calendar_calendar_reset_direct in logs
idx = 0
count = 0
lower = logs.lower()
while True:
    idx = lower.find('calendar_calendar', idx)
    if idx == -1:
        break
    count += 1
    start = max(0, idx - 80)
    end = min(len(logs), idx + 80)
    print(f"Occurrence {count} at {idx}:")
    print(f"  ...{logs[start:end]}...")
    idx += 1

print(f"\nTotal: {count}")
