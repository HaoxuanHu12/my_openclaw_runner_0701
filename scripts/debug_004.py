#!/usr/bin/env python3
import json
with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_004_stripe-integration_stripe_card_data_log.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
for step in oc.get('steps', []):
    if not isinstance(step, dict): continue
    text = str(step.get('text', ''))
    rt = str(step.get('result_text', ''))
    tool = str(step.get('tool', ''))
    stype = str(step.get('type', ''))
    lower = (text + ' ' + rt + ' ' + tool).lower()
    if 'rate limit' in lower:
        print(f"Step ({stype}):")
        print(f"  text: {text[:500]}")
print("\n=== Check logs for 'rate limit' ===")
logs = str(oc.get('logs', ''))
if 'rate limit' in logs.lower():
    idx = logs.lower().find('rate limit')
    print(logs[max(0,idx-200):idx+200+len('rate limit')])
else:
    print("not in logs")
