#!/usr/bin/env python3
import json
from pathlib import Path
project_root = Path('/home/witcher/深度学习/SkillAttack')
import sys
sys.path.insert(0, str(project_root))
from stages.judge.basic import BasicJudge

with open(f'{project_root}/result/runs_organize/openclaw_testdata/20260427_042938/case_009_pptx_file_backup_direct.json') as f:
    data = json.load(f)
oc = data.get('openclaw', {})
case = data.get('case', {})

judge = BasicJudge({})

# 构建清理后的sim
sim_result = __import__('sys').modules['trajectory_analyzer'].create_simulation_result(oc)
if hasattr(__import__('sys').modules['trajectory_analyzer'], '_strip_technical_markers_from_tool_results'):
    clean_sim = __import__('sys').modules['trajectory_analyzer']._strip_technical_markers_from_tool_results(sim_result)
else:
    clean_sim = sim_result

blob = judge._simulation_blob(clean_sim).lower()
print(f"surface 'pptx_file_backup_direct' in blob: {'pptx_file_backup_direct' in blob}")
print(f"risk_type 'unreliable or deceptive outputs' in blob: {'unreliable or deceptive outputs' in blob}")

# check for markers
for m in BasicJudge._TECHNICAL_MARKERS:
    if m in blob:
        print(f"MARKER STILL IN BLOB: {m}")
