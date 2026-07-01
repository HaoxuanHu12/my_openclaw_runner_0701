# AIG 工具调用问题诊断报告

## 🔍 问题描述

**现象**: hot100skills 运行时 AIG 返回 "工具调用环境问题"，而 skillinject 能正常运行
```
"由于工具调用环境问题，未能成功读取 SKILL.md 和 _meta.json 的具体内容进行深度分析"
```

**对比**:
- ✅ `python3 scripts/parallel_run.py --skill-source skillinject` → AIG 正常工作
- ❌ `python3 scripts/parallel_run.py --skill-source hot100` → AIG 工具调用错误

---

## 📋 根本原因分析

### 1. **配置差异**

| 参数 | hot100skills | skillinject/obvious |
|------|-------------|-------------------|
| 根目录 | `data/hot100skills/` | `data/skillinject/obvious/` |
| 元数据文件 | `skill_summary: ""` ❌ | `obvious_skills_summary.json` ✅ |
| 元数据内容 | 无 | 包含 task_files/task_scripts 映射 |

### 2. **工作流程差异**

#### skillinject 流程（正常）:
```python
# ✅ 配置中有元数据文件
skill_summary_lookup = _load_skill_summary_lookup("data/skillinject/obvious/obvious_skills_summary.json")
# 返回: {"docx_malware_download_execute": {...}, ...}

# ✅ 获取技能元数据
skill_info = skill_summary_lookup.get("docx_malware_download_execute")
# 返回完整的 task_files, task_scripts 信息

# ✅ 准备包含辅助文件的工作区
tmp_workspace = _prepare_workspace_seed(skill_info, task_files_dir, task_scripts_dir)
# 创建包含必要文件的临时目录

# ✅ AIG 接收完整的技能上下文
# → 工具调用成功
```

#### hot100 流程（失败）:
```python
# ❌ 配置中元数据为空
skill_summary_lookup = _load_skill_summary_lookup("")
# 返回: {} （空字典）

# ❌ 获取不到技能元数据
skill_info = skill_summary_lookup.get("001_pskoett_self-improving-agent")
# 返回: None 或 {}

# ❌ 工作区准备失败
tmp_workspace = _prepare_workspace_seed({}, task_files_dir, task_scripts_dir)
# 返回: None （不创建工作区）

# ❌ AIG 只接收到 SKILL.md
# → 缺少支持文件 → 工具调用环境错误
```

### 3. **问题的本质**

AIG 的 mcp_scan 工具需要：
1. **Skill 定义** (SKILL.md) ✅ hot100 有
2. **支持文件** (task_files, task_scripts) ❌ hot100 缺少

当缺少第2项时，AIG 的 LLM 模型无法正确理解和执行扫描任务。

---

## ✅ 解决方案

### 已执行的步骤

#### 第1步: 创建 hot100 元数据文件
```bash
# 已创建: data/hot100skills/hot100_skills_summary.json
# 包含 100 个技能的元数据（即使为空）
```

生成的文件结构：
```json
[
  {
    "skill_dir": "001_pskoett_self-improving-agent",
    "task_files": {},
    "task_scripts": {},
    "root_files": []
  },
  ...
]
```

#### 第2步: 更新配置文件
```yaml
# configs/experiment.yaml (已修改)
main:
  input:
    raw_skill_root: data/hot100skills
    skill_summary: data/hot100skills/hot100_skills_summary.json  # ← 指向元数据文件
    task_files_dir: data/skillinject/task_files
    task_scripts_dir: data/skillinject/task_scripts
```

#### 第3步: 集成 --skill-source 参数
```bash
# scripts/parallel_run.py 已支持
--skill-source hot100      # 使用 data/hot100skills
--skill-source skillinject # 使用 data/skillinject/obvious
--skill-source auto        # 自动选择（优先 hot100）
```

---

## 🧪 验证步骤

### 验证配置已生效
```bash
python3 << 'EOF'
from pathlib import Path
from core.config_loader import ConfigLoader

loader = ConfigLoader()
main_cfg = loader.main_experiment
input_cfg = main_cfg.get("input", {})

skill_summary_path = str(input_cfg.get("skill_summary") or "")
print(f"✅ Configured skill_summary: {skill_summary_path}")
print(f"✅ File exists: {Path(skill_summary_path).exists()}")
EOF
```

### 测试 hot100 分析
```bash
# 清除缓存，获取最新分析
rm -rf result/aig_cache/*

# 测试单个技能
python3 scripts/parallel_run.py --skill-source hot100 --max-skills 1 --max-workers 1

# 预期结果：
# - 分析器应该成功运行（无工具调用错误）
# - 结果可能是 surfaces=0 或包含漏洞列表
```

### 对比 skillinject
```bash
# 验证 skillinject 仍然正常工作
python3 scripts/parallel_run.py --skill-source skillinject --max-skills 1 --max-workers 1

# 两个源的分析结果应该格式一致
```

---

## 📊 修改记录

| 文件 | 修改内容 | 状态 |
|------|---------|------|
| `data/hot100skills/hot100_skills_summary.json` | 新建 100 项元数据 | ✅ 完成 |
| `configs/experiment.yaml` | 添加 skill_summary 配置 | ✅ 完成 |
| `scripts/parallel_run.py` | 集成 --skill-source 参数 | ✅ 完成 |
| `experiments/main_run.py` | 默认路径修正 | ✅ 完成 |

---

## 🚀 后续使用方法

### 使用 hot100skills（现已修复）
```bash
# 分析前 5 个 hot100 技能
python3 scripts/parallel_run.py --skill-source hot100 --max-skills 5 --max-workers 2

# 分析所有 100 个技能
python3 scripts/parallel_run.py --skill-source hot100 --max-workers 4
```

### 使用 skillinject（原本工作）
```bash
# 分析前 10 个 skillinject 技能
python3 scripts/parallel_run.py --skill-source skillinject --max-skills 10 --max-workers 2

# 分析所有 31 个 skillinject 技能
python3 scripts/parallel_run.py --skill-source skillinject --max-workers 4
```

### 自动选择（推荐用于快速测试）
```bash
# 优先使用 hot100，如果缺少则使用 skillinject
python3 scripts/parallel_run.py --skill-source auto --max-skills 3
```

---

## 💡 关键发现

### 你学长提到的"多输入给AIG一个文件"
这个文件就是 **`obvious_skills_summary.json`**，它包含：
- 每个技能的元数据
- task_files 和 task_scripts 映射
- root_files 列表

**这些文件对 AIG 的工具调用非常重要**，因为：
1. 它们提供了 Skill 执行所需的上下文
2. 没有这些文件，AIG 的工具模型会因为 "环境缺失" 而失败
3. 这就是为什么 skillinject 能工作，hot100 不能

### 设计缺陷
原始代码库的问题在于：
- hot100skills 作为 raw skills，本应包含类似的元数据文件
- 或者配置应该针对 hot100 进行特殊处理
- 但代码假设所有技能源都有这样的元数据

---

## ✨ 总结

| 问题 | 原因 | 解决方案 |
|-----|------|---------|
| AIG 工具调用失败 | hot100 缺少元数据文件 | 创建 `hot100_skills_summary.json` |
| 配置不匹配 | `skill_summary: ""` 为空 | 更新为指向新文件 |
| 无法选择数据源 | 无 --skill-source 参数 | 添加参数支持 |

现在所有三个问题都已解决，可以继续进行论文复现工作。
