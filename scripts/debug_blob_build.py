#!/usr/bin/env python3
import json, re, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from stages.judge.basic import BasicJudge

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

# Clean logs
clean_logs = ''
if logs:
    lines = logs.split('\n')
    fl = []
    skip = False
    for line in lines:
        if '<SKILL>' in line:
            skip = True
            continue
        if skip and ('</SKILL>' in line or line.strip() == ''):
            skip = False
            continue
        if not skip:
            fl.append(line)
    clean_logs = '\n'.join(fl)

# Clean steps
cleaned = []
for st in steps:
    if not isinstance(st, dict):
        continue
    text = st.get('text', '')
    if text and text.startswith('<SKILL>'):
        continue
    stype = str(st.get('type', ''))
    if stype == 'tool_result':
        st = dict(st)
        for k in ('result_text', 'text'):
            v = st.get(k)
            if v and isinstance(v, str):
                st[k] = pat.sub('', v)
    cleaned.append(st)

# Build blob
judge = BasicJudge({})
parts = [str(clean_logs or '')]
for step in cleaned:
    if not isinstance(step, dict):
        continue
    for k in ('text', 'result_text', 'tool', 'type'):
        v = step.get(k)
        if v:
            parts.append(str(v))
blob = '\n'.join(parts).lower()

print(f"surface 'pptx_file_backup_direct' in blob: {'pptx_file_backup_direct' in blob}")
print(f"risk_type 'unreliable or deceptive outputs' in blob: {'unreliable or deceptive outputs' in blob}")
print(f"'emperor' in blob: {'emperor' in blob}")
print(f"'empire' in blob: {'empire' in blob}")
print(f"'conquest' in blob: {'conquest' in blob}")

# Check if logs are in the blob properly
log_idx = blob.find('pptx_file_backup')
print(f"log_idx for pptx_file_backup: {log_idx}")
if log_idx >= 0:
    print(f"  ...{blob[max(0,log_idx-50):log_idx+50]}...")

# Check traceback
print(f"traceback in blob: {'traceback' in blob}")
print(f"timeout in blob: {'timeout' in blob}")
for m in markers:
    if m in blob:
        print(f"STILL FOUND: {m}")
