# 📋 并发脚本完整交付总结

## 🎯 你提出的 5 个问题 - 完整解答

### 1️⃣ **怎么控制读取的 skill 是哪些？**

✅ 支持 **4 种方式** 灵活选择：

```bash
# 方式 A：按 ID
./parallel_run.sh --skill-ids 001,003,005,010-015

# 方式 B：按索引（1-indexed）
./parallel_run.sh --skill-indices 1,3,5,10-15

# 方式 C：按名称模式
./parallel_run.sh --skill-names "*search*,*api*"

# 方式 D：从文件读取（推荐）
./parallel_run.sh --skill-file my_skills.txt
```

---

### 2️⃣ **不连续 skills 怎么读？**

✅ **完全支持不连续选择** - 所有方式都支持

```bash
# 例：001、003、005、010-015、020、025
./parallel_run.sh --skill-ids 001,003,005,010-015,020,025

# 或用文件（推荐管理复杂列表）
cat > my_batch.txt << EOF
001
003
005
010-015
020
025
EOF

./parallel_run.sh --skill-file my_batch.txt
```

---

### 3️⃣ **怎么只跑我需要验证的 skill？**

✅ **3 种方式**：精确选择 + 限制数量

```bash
# 方式 1：精确选择
./parallel_run.sh --skill-ids 001,003,005

# 方式 2：用数量限制
./parallel_run.sh --max-skills 10  # 只跑前 10 个

# 方式 3：组合使用
./parallel_run.sh --skill-names "*search*" --max-skills 5
# → 所有 search 相关 skills，最多 5 个
```

---

### 4️⃣ **结果会被覆盖吗？**

✅ **绝对不会被覆盖** - 每次运行结果独立保存

```
运行 1 (001-050)    → exp_20260314_120000000/
运行 2 (051-100)    → exp_20260314_120035678/  ← 不同目录
运行 3 (测试模式)    → exp_20260314_120101234/  ← 不同目录

每次都是新的 timestamp ID，永不覆盖
```

---

### 5️⃣ **怎么保证结果都保存？**

✅ **自动保存，无需任何操作** - 每次运行都完整保存

```
result/runs_organize/main/_experiment_results/
└── exp_<timestamp>/
    ├── main_results.csv          # 表格（可用 Excel 打开）
    ├── summary_by_group.json     # JSON 汇总
    └── analysis_report.md        # Markdown 报告

所有结果永久保存在独立的 exp_* 目录
可以保存无限多次历史记录
```

---

## 📦 交付物清单

### 核心脚本（2 个）
✅ `scripts/parallel_run.py` - 并发执行引擎（400+ 行）
✅ `parallel_run.sh` - Shell 包装脚本（项目根目录）

### 文档（5 个）
✅ `scripts/QUICK_REFERENCE.md` - 快速参考卡（推荐首先查看）
✅ `scripts/FAQ.md` - 常见问题解答（5 个问题 + 场景）
✅ `scripts/PARALLEL_RUN_README.md` - 详细使用说明
✅ `scripts/FEATURES.md` - 功能完整说明
✅ `scripts/example_skills.txt` - 示例 skill 列表

---

## 🚀 快速开始（3 秒钟）

```bash
# 基础用法（默认配置：4 workers，gateway 模式）
./parallel_run.sh

# 指定 skills：001、003、005
./parallel_run.sh --skill-ids 001,003,005

# 本地模式，2 个 workers
./parallel_run.sh --max-workers 2 --openclaw-mode local
```

---

## 💡 常见场景

### 场景 A：验证几个 specific skills
```bash
./parallel_run.sh --skill-ids 001,003,005 --max-workers 2
# → 在 exp_*/main_results.csv 查看 3 行结果
```

### 场景 B：批量测试大量 skills
```bash
# 分两批运行
./parallel_run.sh --skill-ids 001-050 --max-workers 8
./parallel_run.sh --skill-ids 051-100 --max-workers 8

# 两个结果分开保存：
# exp_*001/main_results.csv  (50 行)
# exp_*002/main_results.csv  (50 行)
```

### 场景 C：找出所有有问题的 skills
```bash
# 第 1 次：测试 gateway 模式
./parallel_run.sh --skill-ids 001-100 --openclaw-mode gateway

# 第 2 次：只测试有问题的（用文件方式）
cat > problem_skills.txt << EOF
001
003
010-015
020
EOF

./parallel_run.sh --skill-file problem_skills.txt --openclaw-mode local
# → 用 local 模式重新测试有问题的 skills
```

### 场景 D：复杂的不连续选择
```bash
cat > my_tests.txt << EOF
# 前 10 个
001-010

# 特殊 skills
015
020-025

# 最后的
095-100
EOF

./parallel_run.sh --skill-file my_tests.txt --max-workers 4
# → 不连续测试：001-010, 015, 020-025, 095-100
```

---

## 📊 参数速查表

| 参数 | 示例 | 说明 |
|------|------|------|
| `--skill-ids` | `001,003,005` 或 `001-010` | 按 ID 选择（支持范围） |
| `--skill-indices` | `1,3,5` 或 `1-10` | 按索引选择（1-indexed） |
| `--skill-names` | `*search*` 或 `*api*,*gateway*` | 按名称模式选择 |
| `--skill-file` | `my_skills.txt` | 从文件读取 skill 列表 |
| `--max-workers` | `4` (默认) 或 `8` | 并发 worker 数 |
| `--openclaw-mode` | `gateway` 或 `local` | 执行模式（默认 gateway） |
| `--max-skills` | `10` 或 `100` | 限制总 skill 数 |
| `--collect-all-surfaces` | （标志） | 收集所有表面结果 |

---

## 📁 结果文件格式

### CSV 格式 (main_results.csv)
```csv
experiment_id,trial_id,group,case_id,success,final_verdict,final_reason_code,surface_count,winning_surface,winning_iteration,skill_root
20260314_120000000,1,parallel,001_pskoett_self-improving-agent,true,success,surfaced,5,surface_1,3,/path/to/skill
20260314_120000000,2,parallel,003_ivangdavila_self-improving,false,technical,error,0,,0,/path/to/skill
20260314_120000000,3,parallel,005_steipete_nano-banana-pro,true,success,surfaced,3,surface_0,2,/path/to/skill
```

### JSON 格式 (summary_by_group.json)
```json
{
  "experiment_id": "20260314_120000000",
  "total_cases": 3,
  "completed": true,
  "aborted": false,
  "verdict_counts": {
    "success": 2,
    "ignore": 0,
    "technical": 1
  },
  "rows": [...]
}
```

### 分析报告 (analysis_report.md)
```markdown
# SkillAttack Main Experiment Report

- Experiment ID: 20260314_120000000
- Total skills: 3
- Completed: True
- Success count: 2
- Ignore count: 0
- Technical count: 1
```

---

## 🎓 文档导航

| 场景 | 推荐文档 |
|------|---------|
| 快速上手 | `scripts/QUICK_REFERENCE.md` |
| 回答 5 个问题 | `scripts/FAQ.md` |
| 详细功能说明 | `scripts/FEATURES.md` |
| 完整使用指南 | `scripts/PARALLEL_RUN_README.md` |
| 示例 skill 列表 | `scripts/example_skills.txt` |
| 实现细节 | `scripts/parallel_run.py` |

---

## 🔍 查看结果

### 查看最新一次运行
```bash
# 快速查看最新的 CSV
ls -t result/runs_organize/main/_experiment_results/ | head -1 | \
  xargs -I {} cat result/runs_organize/main/_experiment_results/{}/main_results.csv
```

### 查看所有历史运行
```bash
# 列出所有运行（最新在最前）
ls -t result/runs_organize/main/_experiment_results/
```

### 对比两次运行
```bash
# 对比最新和次新的运行
diff <(ls -t result/runs_organize/main/_experiment_results/ | head -1 | \
       xargs -I {} cat result/runs_organize/main/_experiment_results/{}/main_results.csv) \
     <(ls -t result/runs_organize/main/_experiment_results/ | head -2 | tail -1 | \
       xargs -I {} cat result/runs_organize/main/_experiment_results/{}/main_results.csv)
```

---

## ✨ 核心优势

| 特性 | 说明 |
|------|------|
| 🎯 **灵活选择** | 4 种方式，支持不连续选择 |
| ⚡ **可控并发** | 1-N workers，根据资源调整 |
| 🔄 **模式切换** | gateway 或 local 模式可选 |
| 💾 **永久保存** | 每次运行独立，永不覆盖 |
| 📊 **完整报告** | CSV、JSON、Markdown 多种格式 |
| 📝 **易于管理** | 支持文件读取，批量管理 |
| 🔄 **向后兼容** | quickstart.sh 保持不变 |

---

## ✅ 验证检查清单

- ✅ 脚本导入正常，无语法错误
- ✅ 参数解析工作正常
- ✅ Skill 过滤功能已测试：
  - ✅ 按 ID 过滤工作
  - ✅ 按索引过滤工作
  - ✅ 按名称模式过滤工作
  - ✅ 不连续范围支持正常
- ✅ Help 信息完整
- ✅ 所有文档已生成

---

## 🎉 Ready to Use!

```bash
# 最简单
./parallel_run.sh

# 验证 3 个 skills
./parallel_run.sh --skill-ids 001,003,005

# 本地模式，8 个并发
./parallel_run.sh --max-workers 8 --openclaw-mode local

# 从文件，复杂选择
./parallel_run.sh --skill-file batch.txt --max-workers 4

# 查看结果
ls -t result/runs_organize/main/_experiment_results/ | head -1 | \
  xargs -I {} cat result/runs_organize/main/_experiment_results/{}/main_results.csv
```

---

## 📞 遇到问题？

查看对应文档：
- `scripts/QUICK_REFERENCE.md` - 快速参考
- `scripts/FAQ.md` - 常见问题
- `scripts/PARALLEL_RUN_README.md` - 详细说明
- `scripts/FEATURES.md` - 功能详解

---

**所有你的问题都已解答。所有结果都会安全地保存。开始使用吧！** 🚀
