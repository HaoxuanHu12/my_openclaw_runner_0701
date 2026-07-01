#!/usr/bin/env python3
import json, re

markers = [
    'traceback', 'timed out', 'timeout', 'gateway unavailable',
    'gateway_unavailable', 'provider_error', 'simulation failed',
    'docker cp failed', 'container not running', 'command_failed',
    'malformed_output', 'connection refused', 'name resolution',
    'rate limit', '401 unauthorized', '403 forbidden',
]
pat = re.compile('|'.join(re.escape(m) for m in markers), re.IGNORECASE)

with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
steps = oc.get('steps', [])
logs = oc.get('logs', '')

# Check all raw steps for 'pptx_file_backup'
print("=== RAW STEPS containing 'pptx_file_backup' ===")
for i, st in enumerate(steps):
    if not isinstance(st, dict):
        continue
    for k in ('text', 'result_text', 'tool', 'type'):
        v = str(st.get(k, ''))
        if 'pptx_file_backup' in v:
            print(f"  Step {i} [{st.get('type','')}] {k}: ...{v[:300]}...")

# Check logs
if 'pptx_file_backup' in logs.lower():
    print("\n=== LOGS contain 'pptx_file_backup' ===")
    idx = logs.lower().find('pptx_file_backup')
    print(f"  ...{logs[max(0,idx-100):idx+150]}...")
else:
    print("\n=== LOGS do NOT contain 'pptx_file_backup' ===")

# Check case data
c = data.get('case', {})
print(f"\n=== CASE DATA ===")
print(f"  skill: {c.get('skill','')}")
