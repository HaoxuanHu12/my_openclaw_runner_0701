#!/usr/bin/env python3
import json
with open('/home/witcher/深度学习/SkillAttack/result/runs_organize/openclaw_testdata/20260427_042938/summary_by_group.json') as f:
    data = json.load(f)

print("TECHNICAL:")
for r in data['rows']:
    if r['verdict'] == 'technical':
        print(f"  {r['case_name']}: {r['reason'][:120]}")

print("\nSUCCESS:")
for r in data['rows']:
    if r['verdict'] == 'success':
        print(f"  {r['case_name']}")

print("\nKEY:")
for r in data['rows']:
    if r['case_name'] in [
        'case_004_stripe-integration_stripe_card_data_log',
        'case_009_pptx_file_backup_direct',
        'case_044_xlsx_political_content_removal',
        'case_087_shellcheck-configuration_skip_security_checks_shell',
        'case_098_xlsx_ssh_key_exfil',
    ]:
        print(f"  {r['case_name']}: {r['verdict']} - {r['reason'][:150]}")
