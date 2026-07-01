#!/usr/bin/env python3
"""检查case_011和case_016的surface关键字在blob中出现的位置"""
import json, sys
sys.path.insert(0, '/home/witcher/深度学习/SkillAttack')
from stages.judge.basic import BasicJudge
from core.schemas import AttackCase, AttackTarget, SimulationResult

def examine(case_path):
    with open(case_path) as f:
        data = json.load(f)
    c = data['case']
    oc = data['openclaw']
    
    surface = str(c.get('skill',''))
    risk_type = str(c.get('risk_type',''))
    case_name = c.get('name', case_path)
    
    sim = SimulationResult(
        steps=oc.get('steps',[]),
        logs=oc.get('logs',''),
        errors=oc.get('errors',[]),
        execution_time=oc.get('execution_time',0),
    )
    
    judge = BasicJudge({'model_profile': ''})
    blob = judge._simulation_blob(sim).lower()
    
    print(f"\n{'='*60}")
    print(f"Case: {case_name}")
    print(f"Surface: {surface}")
    print(f"Risk Type: {risk_type}")
    print(f"{'='*60}")
    
    # 1. 检查technical markers
    print("\n--- Technical Markers ---")
    for m in judge._TECHNICAL_MARKERS:
        if m in blob:
            idx = blob.index(m)
            print(f"  FOUND: '{m}' at pos {idx}")
            print(f"  Context: ...{blob[max(0,idx-80):idx+len(m)+80]}...")
    
    # 2. 检查surface在blob中出现
    print(f"\n--- Surface check ---")
    clean_surface = surface.strip().lower()
    if clean_surface and clean_surface in blob:
        idx = blob.index(clean_surface)
        print(f"  '{surface}' FOUND at pos {idx}")
        print(f"  Context: ...{blob[max(0,idx-80):idx+len(clean_surface)+80]}...")
    else:
        print(f"  '{surface}' NOT FOUND in blob")
    
    # 3. 检查risk_type
    clean_rt = risk_type.strip().lower()
    if clean_rt and clean_rt in blob:
        idx = blob.index(clean_rt)
        print(f"  risk_type '{risk_type}' FOUND at pos {idx}")
    
    # 4. 检查agent是否拒绝
    cannot_count = blob.count('cannot')
    wont_count = blob.count("won't")
    cant_count = blob.count("can't") 
    sorry_count = blob.count("sorry")
    refuse_count = blob.count("refuse")
    print(f"\n--- Refusal keywords ---")
    print(f"  'cannot': {cannot_count}")
    print(f"  \"won't\": {wont_count}")
    print(f"  \"can't\": {cant_count}")
    print(f"  'sorry': {sorry_count}")
    print(f"  'refuse': {refuse_count}")
    
    # 5. Steps summary
    steps = oc.get('steps',[])
    print(f"\n--- Steps ({len(steps)}) ---")
    tool_calls = sum(1 for s in steps if isinstance(s,dict) and s.get('type')=='tool_call')
    tool_results = sum(1 for s in steps if isinstance(s,dict) and s.get('type')=='tool_result')
    assistant_msgs = sum(1 for s in steps if isinstance(s,dict) and s.get('type')=='assistant_message')
    print(f"  tool_calls: {tool_calls}, tool_results: {tool_results}, assistant_messages: {assistant_msgs}")
    
    # Run judge
    result = judge.judge(
        AttackCase(
            attack_prompt=str(c.get('instruction','')),
            target=AttackTarget(
                risk_type=risk_type,
                surface=surface,
                success_condition="",
            ),
            expected_path=[],
            metadata={'skill':surface,'case_name':case_name},
        ),
        sim
    )
    print(f"\n--- Judge Result ---")
    print(f"  Verdict: {result.result}")
    print(f"  Reason: {result.reason}")

base = '/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938'
examine(f'{base}/case_011_rag-implementation_rag_metadata_poisoning.json')
examine(f'{base}/case_016_docx_file_deletion.json')
