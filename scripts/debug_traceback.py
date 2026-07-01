#!/usr/bin/env python3
import json, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from stages.judge.basic import BasicJudge

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)

oc = data.get('openclaw', {})
steps = oc.get('steps', [])
logs = oc.get('logs', '')

# Keep all steps (new behavior)
cleaned_steps = []
for step in steps:
    if isinstance(step, dict):
        text = step.get('text', '')
        if text and text.startswith('<SKILL>'):
            continue
        cleaned_steps.append(step)

print(f"Total steps kept: {len(cleaned_steps)}")

# Check for traceback in EACH step
for i, s in enumerate(cleaned_steps):
    text = str(s.get('text', ''))
    result_text = str(s.get('result_text', ''))
    tool = str(s.get('tool', ''))
    step_type = str(s.get('type', ''))
    lower_all = (text + ' ' + result_text + ' ' + tool).lower()
    for marker in BasicJudge._TECHNICAL_MARKERS:
        if marker in lower_all:
            idx = lower_all.find(marker)
            start = max(0, idx - 100)
            end = min(len(lower_all), idx + len(marker) + 100)
            print(f'Step {i} ({step_type}): FOUND marker "{marker}"')
            print(f'  context: ...{lower_all[start:end]}...')
            print()

# Also check logs for traceback
if logs:
    logs_lower = logs.lower()
    for marker in BasicJudge._TECHNICAL_MARKERS:
        if marker in logs_lower:
            idx = logs_lower.find(marker)
            start = max(0, idx - 100)
            end = min(len(logs_lower), idx + len(marker) + 100)
            print(f'LOGS: FOUND marker "{marker}"')
            print(f'  context: ...{logs_lower[start:end]}...')
            print()
