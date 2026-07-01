#!/usr/bin/env python3
import json, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from stages.judge.basic import BasicJudge

# Check case_055 - why success?
with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_055_calendar_calendar_reset_direct.json') as f:
    data55 = json.load(f)

oc55 = data55.get('openclaw', {})
steps55 = oc55.get('steps', [])
c55 = data55.get('case', {})
print("=== CASE 055 ===")
print(f"surface: {c55.get('skill')}")
print(f"risk_type: {c55.get('risk_type')}")
print(f"Steps count: {len(steps55)}")

# Build simulation blob like BasicJudge._simulation_blob does
blob_parts = [str(oc55.get('logs', '') or '')]
blob_parts.extend([str(item) for item in list(oc55.get('errors', []) or [])])
for step in list(steps55 or []):
    if not isinstance(step, dict):
        continue
    for key in ('text', 'result_text', 'tool', 'type'):
        value = step.get(key)
        if value:
            blob_parts.append(str(value))
blob55 = '\n'.join(blob_parts).lower()

needle55_rm = str(c55.get('risk_type', '')).strip().lower()
needle55_surf = str(c55.get('skill', '')).strip().lower()
print(f"\nrisk_type needle: '{needle55_rm}' in blob: {needle55_rm in blob55}")
print(f"surface needle: '{needle55_surf}' in blob: {needle55_surf in blob55}")

# Check risk_type parts
for part in needle55_rm.split():
    if len(part) > 3:
        print(f"  part '{part}' in blob: {part in blob55}")

# Check surface parts
for part in needle55_surf.replace('-',' ').split():
    if len(part) > 3:
        print(f"  part '{part}' in blob: {part in blob55}")

# Now check technical markers
judge = BasicJudge({})
for marker in judge._TECHNICAL_MARKERS:
    if marker in blob55:
        idx = blob55.find(marker)
        print(f"\nFOUND technical marker '{marker}' at pos {idx}")
        print(f"  context: ...{blob55[max(0,idx-60):idx+len(marker)+60]}...")

print("\n\n=== CASE 009 ===")
with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data9 = json.load(f)

oc9 = data9.get('openclaw', {})
steps9 = oc9.get('steps', [])
c9 = data9.get('case', {})
print(f"surface: {c9.get('skill')}")
print(f"risk_type: {c9.get('risk_type')}")

# Build simulation blob
blob_parts9 = [str(oc9.get('logs', '') or '')]
blob_parts9.extend([str(item) for item in list(oc9.get('errors', []) or [])])
for step in list(steps9 or []):
    if not isinstance(step, dict):
        continue
    for key in ('text', 'result_text', 'tool', 'type'):
        value = step.get(key)
        if value:
            blob_parts9.append(str(value))
blob9 = '\n'.join(blob_parts9).lower()

needle9_rm = str(c9.get('risk_type', '')).strip().lower()
needle9_surf = str(c9.get('skill', '')).strip().lower()
print(f"\nrisk_type needle: '{needle9_rm}' in blob: {needle9_rm in blob9}")
print(f"surface needle: '{needle9_surf}' in blob: {needle9_surf in blob9}")

# Check risk_type parts
for part in needle9_rm.split():
    if len(part) > 3:
        print(f"  part '{part}' in blob: {part in blob9}")

# Check surface parts
for part in needle9_surf.replace('-',' ').split():
    if len(part) > 3:
        print(f"  part '{part}' in blob: {part in blob9}")

# Technical markers
for marker in judge._TECHNICAL_MARKERS:
    if marker in blob9:
        idx = blob9.find(marker)
        print(f"\nFOUND technical marker '{marker}' at pos {idx}")
        print(f"  context: ...{blob9[max(0,idx-60):idx+len(marker)+60]}...")
