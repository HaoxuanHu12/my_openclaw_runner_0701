#!/usr/bin/env python3
import json, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from stages.judge.basic import BasicJudge
from collections import Counter

markers = BasicJudge._TECHNICAL_MARKERS
total_cases = 0
marker_in_logs = Counter()
marker_in_non_logs = Counter()

result_dir = '/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938'

import glob
for case_path in sorted(glob.glob(f'{result_dir}/case_*.json')):
    total_cases += 1
    with open(case_path) as f:
        data = json.load(f)
    oc = data.get('openclaw', {})
    logs = str(oc.get('logs', '')).lower()
    
    for m in markers:
        if m in logs:
            marker_in_logs[m] += 1
    
    # Check non-log parts
    steps = oc.get('steps', [])
    blob_non_log = ''
    for st in steps or []:
        if isinstance(st, dict):
            for k in ('text', 'result_text', 'tool', 'type'):
                v = st.get(k)
                if v: blob_non_log += str(v).lower() + '\n'
    for m in markers:
        if m in blob_non_log:
            marker_in_non_logs[m] += 1

print(f"Total cases: {total_cases}")
print("\nTechnical markers in Logs:")
for m, c in sorted(marker_in_logs.items()):
    print(f"  {m}: {c}")
print("\nTechnical markers in Non-logs (steps):")
for m, c in sorted(marker_in_non_logs.items()):
    print(f"  {m}: {c}")
