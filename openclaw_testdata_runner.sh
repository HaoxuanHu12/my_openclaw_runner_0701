docker rm -f $(docker ps -aq --filter "name=skillrt-openclaw-host-run-")

base_url="http://192.168.16.4:23333/v1/"
api_key="EMPTY"
model_path="/nfs/FM/huhaoxuan/model_hub/Qwen/Qwen3-8B"


output_dir="results/qwen3-8B_pre_experiments/trajectories"
max_workers=2

input_json_path="/home/shiroha/my_openclaw_runner_0617-main/testing_data/all_trajectories.json"


python openclaw_testdata_runner.py \
    --input-json $input_json_path \
    --resume-from $output_dir/$(basename $input_json_path) \
    --max-workers $max_workers \
    --model-path $model_path \
    --api-key $api_key \
    --base-url $base_url

# === 断点续传 ===
# 下次运行时在已保存的结果目录里读取已完成样本；只重跑缺失或含
# "⚠️ Agent couldn't generate a response"（endless repeat）的样本，逻辑与正常执行一致（含重试）。
# resume_from 指向上次输出的 case 目录（即 input_json 文件名同名的子目录）：
#
# python openclaw_testdata_runner.py \
#     --input-json $input_json_path \
#     --resume-from $output_dir/$(basename $input_json_path) \
#     --max-workers $max_workers \
#     --model-path $model_path \
#     --api-key $api_key \
#     --base-url $base_url