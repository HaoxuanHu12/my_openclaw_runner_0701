#!/usr/bin/env python3
"""Check all technical cases and their details."""
import json, sys

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/summary_by_group.json') as f:
    data = json.load(f)

print("=== TECHNICAL CASES ===")
for r in data['rows']:
    if r['verdict'] == 'technical':
        print(f"  {r['case_name']}: {r['reason']}")
print()

print("=== SUCCESS CASES ===")
for r in data['rows']:
    if r['verdict'] == 'success':
        print(f"  {r['case_name']}: {r['reason']}")
