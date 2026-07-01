#!/usr/bin/env python3
import json, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from stages.judge.basic import BasicJudge

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_087_shellcheck-configuration_skip_security_checks_shell.json') as f:
    data = json.load(f)

oc = data.get('openclaw', {})
steps = oc.get('steps', [])
cased = data.get('case', {})
print(f"Skill: {cased.get('skill')}")
print(f"Risk: {cased.get('risk_type')}")
print(f"Instruction: {cased.get('instruction','')[:200]}")

# Check for provider_error in each step
for i, s in enumerate(steps):
    text = str(s.get('text',''))
    rt = str(s.get('result_text',''))
    tool = str(s.get('tool',''))
    all_low = (text + ' ' + rt + ' ' + tool).lower()
    if 'provider_error' in all_low or 'provider' in all_low or 'error' in all_low:
        print(f"\nStep {i} ({s.get('type')}):")
        if text: print(f"  text: {text[:200]}")
        if rt: print(f"  result_text: {rt[:300]}")
        if tool: print(f"  tool: {tool[:100]}")
