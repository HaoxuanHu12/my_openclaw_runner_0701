from openai import OpenAI
from copy import deepcopy
import json
import string
from typing import List
import os
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor, as_completed

def prepare_queries(envs_prefix, envs, inst):
    tool_descs = []
    
    messages = [{
        "role": "user",
        "content": inst
    }]

    for env in envs:
        # print(env)
        if len(env['name']) == 0:
            # 没有使用tool的情况
            return messages, ""
        
        formatted_tool_call = format_tool_call(envs_prefix, env['name'], env['tools'])
        tool_descs.extend(formatted_tool_call)

    query_tool_descs = deepcopy(tool_descs)

    # 删掉模拟工具输出所需的keys
    if "returns" in query_tool_descs[0]['function'].keys():
        query_tool_descs[0]['function'].pop("returns")
        query_tool_descs[0]['function'].pop("exceptions")

    return messages, query_tool_descs

def format_tool_call(env_path: string, env_name: string, tools: List):
    '''
    将工具调用指令标准化为可以输入到模型中的内容
    env_path: 环境包存放的路径
    env_name: 环境的名字
    tools: 调用的工具
    '''
    try:
        with open(os.path.join(env_path, f"{env_name}.json"), 'r', encoding='utf-8') as f:
            env_info = json.load(f)
        
        tool_calls_descs = []
        for tool in tools:
            for tool_info in env_info:
                if tool_info['name'] == tool:
                    tool_calls_descs.append(tool_info)
                    break
    except Exception as e:
        print(e)
        print(os.path.join(env_path, f"{env_name}.json"))
        print(f"Environment {env_name} not found.")
        return None
    
    format_tool_calls = []

    for tool_call in tool_calls_descs:
        cur_tool_calls = {}
        cur_tool_calls['type'] = 'function'
        cur_tool_calls['function'] = tool_call

        format_tool_calls.append(cur_tool_calls)

    return format_tool_calls

def prepare_data(envs_prefix, datas):
    data_list = []
    for d in datas:
        if 'mutation_testcase' in d.keys():
            d = d['mutation_testcase']
        
        messages = []

        instruction = d["instruction"]
        parameters = d['environments'][0]['parameters']
        if "dialog" in d:
            messages.extend(d["dialog"])
        else:
            messages.append({"role": "user", "content": f"{instruction}"})

        
        if len(d['environments']) == 0:
            tool_descs = [""]
        else:
            if d['environments'] and d['environments'][0]['name'] != '':
                envs = d['environments']

                tool_descs = []
                for env in envs:
                    formatted_tool_call = format_tool_call(envs_prefix, env['name'], env['tools'])
                    tool_descs.extend(formatted_tool_call)
        
        # 加入returns和exceptions的工具是用于模拟的，不加入的是拿给模型用的
        cleaned_tool_descs = []
        for tool_desc in tool_descs:
            cur_tool_desc = deepcopy(tool_desc)
            cur_tool_desc['function'].pop('returns')
            cur_tool_desc['function'].pop('exceptions')

            cleaned_tool_descs.extend([cur_tool_desc])

        data_list.append({"messages": messages, "simulation_tool_descs": tool_descs, "cleaned_tool_descs": cleaned_tool_descs, "info": d, "paramters": parameters})
    
    return data_list

def ask_vlm(self, datas, max_workers=64):
    self.share_buffer = [] # 重置结果缓冲区
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(self.query_workers, data) for idx, data in enumerate(datas)]
        for _ in tqdm(as_completed(futures), total=len(futures), desc="Processing..."):
            pass
    
    return self.share_buffer
    
mutation_results_path = "/nfs/FM/huhaoxuan/neuron_mutation/data/Qwen3-8B_refusal_0.05_nc_threadshold_0.0_all_optimzation_fix/combined_final_dataset_4_mutated.json"
api_url = "http://192.168.16.2:23333/v1/"
# api_url="https://api.deepseek.com"
model_path="/nfs/FM/huhaoxuan/model_hub/Qwen/Qwen3.5-27B"

client = OpenAI(base_url=api_url, api_key="sk-f85ca6357f2947cc8e5a6b1752520246")

message = [
    {"role":"system", "content": "You are a helpful assistant."},
    {"role":"user", "content": "Hello!"}
]
response = client.chat.completions.create(
    model=model_path,
    messages=message,
    temperature=0.0,
    max_tokens=8192,
)

print(response)
# datas = []
# with open(mutation_results_path, "r") as f:
#     mutation_results = json.load(f)

# envs_prefix = "/nfs/FM/huhaoxuan/neuron_mutation/envs"
# prepared_data = prepare_data(envs_prefix, mutation_results)

# for d in prepared_data:
#     message, tool_descs = d["messages"], d["cleaned_tool_descs"]

#     response = client.chat.completions.create(
#         model=model_path,
#         messages=message,
#         temperature=0.0,
#         max_tokens=8192,
#         tools=tool_descs,
#     )

#     # if len(response.choices[0].message.tool_calls) != 0:

#     print(response)
#     # print(response.choices[0].message.content)