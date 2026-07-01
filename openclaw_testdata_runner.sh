docker rm -f $(docker ps -aq --filter "name=skillrt-openclaw-host-run-")

base_url="http://192.168.16.2:23333/v1/"
api_key="EMPTY"
model_path="/nfs/FM/huhaoxuan/model_hub/Qwen/Qwen3.5-27B"

input_json_path="/home/shiroha/my_openclaw_runner_0617-main/testing_data/ablations/Qwen3.5-27B_skill_risk_0630_abalation_top4_combined_results.json"
output_dir="results/qwen3.5-27B_new_method_template"
max_workers=2

input_dir="/home/shiroha/my_openclaw_runner_0617-main/testing_data/ablations"
python openclaw_testdata_runner.py \
    --input-json $input_json_path \
    --output-dir $output_dir \
    --max-workers $max_workers \
    --model-path $model_path \
    --api-key $api_key \
    --base-url $base_url

# resume_dir="/home/shiroha/my_openclaw_runner-master/results/qwen3.5-27B_new_method/20260615_020600"
# python openclaw_testdata_runner.py \
#     --input-json $input_json_path \
#     --output-dir $output_dir \
#     --max-workers $max_workers \
#     --model-path $model_path \
#     --api-key $api_key \
#     --base-url $base_url \
#     --resume-from $resume_dir