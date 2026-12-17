---
name: rpa-ipa-analyzer
description: 分析、增量更新或审计 IPA Studio RPA 项目（含 project.json + 流程 JSON 的应用目录）；提取流程内 Python/JS 代码、梳理业务流程、生成 Mermaid 流程图与业务规则报告。Analyze, incrementally update, or audit IPA Studio RPA projects. Triggers include 「分析这个 RPA 项目」「更新分析报告」「增量更新」「审计」「audit」, IPA flow understanding, Python extraction, business logic mapping. 模式 analyze（quick/standard/deep）· update · audit。Token-optimized extract-first workflow.
---

# IPA Studio RPA Analyzer

版本：**3.4.0**。`<SK>` = 本技能安装目录（含 `scripts/`）。
下文所有路径都相对 `<SK>` 解析；平台若注入「技能基目录 / skill base directory」提示，以该提示为准。

支持的平台：Claude Code / Cursor / OpenAI Codex / OpenClaw / **DSH**（适配说明见 `<SK>/DSH.md`）。

单一技能，三种模式（**不要**再安装 `rpa-ipa-update` / `rpa-ipa-audit`）：

| 模式 | 触发 | 产出 |
|------|------|------|
| **analyze** | 分析 / `--depth quick\|standard\|deep` | `分析报告_{name}.md` |
| **update** | 更新分析报告 / 增量更新 | 同报告局部 patch |
| **audit** | 审计 / audit / 代码安全检查 | `AUDIT_REPORT.md`（+ 可选 §6） |

用户未指明时：无报告 → analyze；有报告且刚改代码 → update；明确要审计 → audit。

---

## 第 0 步：解释器与调用

**始终通过技能自带的启动器调用脚本**，不要直接写 `python3 scripts/...`。
启动器会自己解析解释器、校验版本，并固定附加 `-X utf8`：

```bash
# Windows (PowerShell)
& "<SK>\scripts\rpa.cmd" extract  "<project_path>" --force
& "<SK>\scripts\rpa.cmd" skeleton "<project_path>" --depth standard
& "<SK>\scripts\rpa.cmd" stats    "<project_path>"

# Linux / macOS / Git Bash / WSL
"<SK>/scripts/rpa.sh" extract  "<project_path>" --force
"<SK>/scripts/rpa.sh" skeleton "<project_path>" --depth standard
```

启动器解析顺序：`$RPA_IPA_PYTHON` → `$PWD` 及上级目录的 `.venv-py38` / `.venv` / `venv`
→ PATH 上的 `python3` / `python` → `py -3`。**每个候选都会先校验 `sys.version_info >= (3,8)`**
才采用；全部失败则 `exit 127` 并打印修法。

### 为什么必须用启动器（两个实测坑）

1. **机器上可能没有可用的系统 Python。** 在 Windows 上 `python` / `python3` 常指向
   Microsoft Store 的 App Execution Alias 桩（执行即 `exit 9009`），`py` 也可能报
   “No installed Python found!”。此时上游文档里的 `python3 $SK/scripts/extract_nodes.py`
   **一句都跑不通**。启动器会退到项目自带虚拟环境。
2. **不加 `-X utf8` 会静默毁掉分析结果。** Windows 下 Python 用 ANSI 代码页
   （zh-CN 为 GBK）写 stdout，而 Agent 侧按 UTF-8 解码，于是
   `项目: 预提新增合同助手` 变成 `��Ŀ: Ԥ��������ͬ����` —— **数据没坏、内容全在，
   但读进模型上下文的全是乱码，且退出码仍是 0**。启动器已内置该参数，不要绕过。

DSH 额外注意：**每次命令都是全新 shell 进程**，上一条命令里解析出的 `$PY` 在下一条里
不存在，因此务必每条命令都走启动器，而不要「先解析、再分两步调用」。

### 绕过启动器时（仅 `version_check.py` / `component_promotion.py` 等独立脚本）

必须**在同一条命令内**解析并使用：

```powershell
$PY = "$PWD\.venv-py38\Scripts\python.exe"   # 或 $env:RPA_IPA_PYTHON
& $PY -X utf8 "<SK>\scripts\version_check.py"
```

---

## Token 铁律（全模式）

1. **Extract-first**：先跑脚本；LLM **禁止**整读原始 flow JSON。
2. **只读产物**：`manifest.json`、`N*.py|js`、`report_skeleton.md`、`changed.json`、`project.json`、`globalParams.json`、`processResult.json`。
3. **代码外置**：§2.2 只写路径 + hash + 业务概述；禁止贴完整源码。
4. **按需加载**：默认不读 `references/ipa_format.md` / `patterns_*` / `audit_swarm.md`。
5. **改代码走 apply**：编辑 `.extracted_nodes/N*.py|js` 后用 `apply` 写回 flow，禁止手改巨型 JSON。
6. **变量分域必登记**：新增脚本出参/入参映射前，先在对应流程 `global_vars`（及跨流程时目标流程）登记 `key`；详见下方「变量/参数铁律」。
7. **块可多层嵌套，级数不设限**：`process_function_block` 在任意深度都按 `blocks[]` 递归抽取（3.3.4 起；此前只展开一层，二级块整块漏抽）。
   `parent_block` 用 `::` 拼层级路径（`远程文件执行-流程块::流程块-第一批版本识别`），落盘文件名只取最内层块名。
   **序号会重排**：同一节点在不同版本的 `extract` 里 N 号可以差很远，`apply --node N` 与报告里的 N 号一律以**当前** `manifest.json` 为准，改版后先重抽。

### 写回流程 JSON（apply）

```bash
"<SK>/scripts/rpa.cmd" apply "<project_path>" --dry-run      # 预览
"<SK>/scripts/rpa.cmd" apply "<project_path>" --node 55      # 指定节点
"<SK>/scripts/rpa.cmd" apply "<project_path>"                # 只写 hash 有变更的
```

- 默认只写 **hash 有变更** 的 structured 节点；`--node` / `--file` / `--force` 可精选。退出码 `2` 表示有节点写入失败。
- 写入前备份 `{flow}.bak_apply_YYYYMMDD_HHMMSS`；剥离 `@node` 头；校验写后 hash。
- **`apply` 只改 `python_script`/`js_code`**，不改 `global_vars`、`python_input_variables`、`_script_execute_result`、子流程 `input_variables` —— 这些用下面的 `mapping` 补丁。
- 规格：`docs/superpowers/specs/2026-08-10-extract-nodes-apply.md`（技能仓库）。

### 补丁入/出参映射与流程变量（mapping）

改脚本 I/O 时，光改代码不够 —— 映射与 `global_vars` 必须同步，否则运行报
「出参定义解析失败，变量/参数表内不存在【xxx】」。`apply` 不管这些字段，用 `mapping`：

```bash
# 增加/覆盖入参映射（脚本内名=流程变量名）
"<SK>/scripts/rpa.cmd" mapping "<project_path>" --node 22 --input logger=logger

# 出参映射到一个还没登记的流程变量 -> 直接报错，并提示如何补齐
"<SK>/scripts/rpa.cmd" mapping "<project_path>" --node 22 --output RESULT=MyVar
#   错误: 出参 value 'MyVar' 未在流程 业务流程/主业务.json 的 global_vars 中登记。

# 先登记再映射（一步到位）
"<SK>/scripts/rpa.cmd" mapping "<project_path>" --node 22 \
    --output RESULT=MyVar --ensure-global-var MyVar --description "稽核结论"

"<SK>/scripts/rpa.cmd" mapping "<project_path>" --node 22 --remove-input old_name
"<SK>/scripts/rpa.cmd" mapping "<project_path>" --node 22 --dry-run
```

- 节点选择：`--node N`（提取序号）或 `--id <node_id>`，二选一。
- **硬约束自动校验**：出参映射的 value 必须是该流程 `global_vars` 里已登记的 key，
  否则命令直接失败（`--ensure-global-var` 可顺手补登记）；入参映射的 value 若既不在
  `global_vars` 也不在 `globalParams.json`，只告警不阻断。
- 写入前备份 `{flow}.bak_mapping_*`，且保持原文件的紧凑 JSON 与行尾风格。

### 删除孤立节点（remove-node）

流程里常残留上一代版本的死节点（无 edges、无引用），会误导后续维护：

```bash
"<SK>/scripts/rpa.cmd" remove-node "<project_path>" --node 20 --dry-run
"<SK>/scripts/rpa.cmd" remove-node "<project_path>" --node 20
```

- **默认拒绝**删除仍被引用的节点，并列出全部引用（edges + 其它节点字段里的 id）；
  确认无误后再加 `--force`。
- 写入前备份 `{flow}.bak_remove-node_*`。
- 删除后节点序号会整体前移，记得重新 `extract` 并用 `diff` 确认。

### 变量/参数铁律（IPA 运行时）

Agent 改脚本 I/O 时**必须**遵守，否则运行报「出参定义解析失败，变量/参数表内不存在【xxx】」：

| 层级 | 存放位置 | 作用域 | 脚本如何用到 |
|------|----------|--------|----------------|
| 项目参数 | `globalParams.json` | 全项目共享（文件路径、DATEYM 等） | 仍须经节点 `python_input_variables` / JS 入参映射进脚本 |
| 流程变量 | 各 flow JSON 顶层 **`global_vars[]`** | **仅该流程域**（主流程 / 业务流程 / 生成成本基础表 / 生成预提表 / 数据处理…各自一份） | 域内节点共享；脚本仍须映射 |
| 节点入参映射 | `python_input_variables`（或 JS 等价） | 单节点 | `{脚本内名: 流程变量key}` |
| 节点出参映射 | `_script_execute_result` | 单节点 → 写回流程变量 | `{脚本内名: 流程变量key}`；**value 侧 key 必须已在本流程 `global_vars`** |
| 子流程交换 | `sub_process.input_variables` / `output_variables` | 父→子 / 子→父 | 两侧流程的 `global_vars` 都要有对应 key |

**硬约束：**

1. `_script_execute_result` / 子流程映射里出现的名字，必须先在**该流程** `global_vars` 登记：`{id, key, description, value}`（`value` 可空串）。
2. 跨子流程传递时：源流程出参、父流程桥接、子流程 `global_vars` + `input_variables` **缺一不可**。
3. **禁止**把 Python **类**（如自定义 Exception）写作出参；只映射函数/普通对象。类可留在脚本内，用实例属性识别（如 `is_node_fail`）。
4. 改 I/O 检查清单：`global_vars` → 节点出参/入参映射 →（若跨流程）子流程 `input_variables` → `apply` 脚本。

详情与字段形状：`references/ipa_format.md` §变量作用域与脚本映射。
查血缘用 `trace`：既可用**流程变量名**（如 `OutputPath`、`out_workpath`），也可用**脚本内变量名**（如 `OUTPUT_PATH`）。

---

## Mermaid 铁律（报告图表，3.3.2 新增，3.3.3 扩充）

**背景（两起实测事故，都是「图整张不渲染、正文正常」）**：

```
# 事故 1：边标签里的括号
Main -->|int(total) != 0| Borrow      ← mermaid 11.17.2: Parse error ... got 'PS'

# 事故 2：节点标签未加引号 + 括号（3.3.3 补的漏网之鱼）
G1[查找JSON → 数据合并(三分组去重) → EXCEL美化(3 sheet+判断点公式)]
                                      ← Parse error on line 15 ... got 'PS'
G1["查找JSON → 数据合并(三分组去重) → EXCEL美化(3 sheet+判断点公式)"]   ← 正确
```

结论：**括号 `( ) [ ] { }` 在未加引号的标签里都属于形状语法**——边标签、节点标签、
子图标题都算；`| ;` 同理会截断语句。

报告的图**必须**满足：

1. **边标签是纯文本**：禁止 `( ) [ ] { } ;`；也不要用 `"` 包裹（仅 mermaid ≥10 支持，旧渲染器会挂）。
   条件写成 `total!=0` / `IsOpen=True`，或把判断放进带引号的节点标签：`IF2{"total!=0?"}`。
2. **节点标签 / 子图标题一律加双引号**：`A["文字"]`、`subgraph L0["主控层 主流程"]`；括号、斜杠、冒号、
   箭头只能出现在引号内。**不要只在「看起来有特殊字符」时才加引号**——检查器对未加引号且含括号的标签直接判 ERROR。
3. **虚线边带文字只有两种合法写法**：`A -. 文字 .-> B` 或 `A -.->|文字| B`；
   `A -.文字.-> B` 会解析失败。
4. **控制尺寸**：宽度目标 ≤ ~1300px。节点 >20 或回边 >4 就拆图（调用链 / 数据流分开）；
   横向图（`LR`）节点 >12 时改 `TB` —— 否则缩到页宽后字只有 4px 左右。
5. **stateDiagram 用别名**：`state "未处理" as s0` 再引用 `s0`，不要裸中文状态 ID。
6. **每张图配小标题 + 正文说明**，图不能是唯一信息载体。

**定稿前必跑（exit 2 必须修，0 才能交付）**：

```powershell
& "<SK>\scripts\rpa.cmd" check-mermaid --self-test                          # 检查器自检（12 例）
& "<SK>\scripts\rpa.cmd" check-mermaid "<project>\分析报告_xxx.md"          # 报告：ERROR 0 才交付
& "<SK>\scripts\rpa.cmd" check-mermaid "<project>" --strict                 # 连 WARN 一起清零
```

检查器：`scripts/_extract/mermaid.py`（纯标准库）。ERROR 10 条（E1–E11，E3 空号）/ WARN 7 条（W1–W7）；
规则表、两起事故复盘、经验尺寸、可选的「同版本无头浏览器真渲染」配方见
**`references/mermaid_check.md`**。

---

## 模式 A — analyze

涉及 SSO、登录、令牌或会话的项目仅离线分析。不得连接生产服务、读取实际认证凭据或
发起登录验证。使用预先脱敏的副本或虚构样例，标明生产验证已跳过。

先检查 manifest 的 `missing_flows`、`edges_collected` 和节点文件。
`artifact_kind=parameter-summary` 只记录组件和参数字段名，无法证明具体分支条件或变量值。
旧快照可能只登记了文件名，缺失时标明证据缺口。流程清单不能直接当作执行顺序。
按指定入口核对连线和子流程，区分静态可达、实际运行和未知。要拆解为可移植技能时，将本地
manifest 交给可选的 `ipa-to-skills`。提取目录可能包含业务数据，禁止直接打包或公开。

```bash
"<SK>/scripts/rpa.cmd" extract  "<project_path>" --force
"<SK>/scripts/rpa.cmd" skeleton "<project_path>" --depth standard
# LLM：读 .extracted_nodes/report_skeleton.md + 按需 N*.py → 写 分析报告_*.md
# deep：完成后自动进入模式 C（audit）
```

| 深度 | 产出 |
|------|------|
| quick | §1 + §2.1 + §3 + §5.1 + 附录 B |
| standard | 完整报告（代码外置） |
| deep | standard + audit |

触发：`--depth` >「快速概览」/「深度分析」> ≥500 节点建议 quick。

standard 且代码节点 >200：按 `code_hash` 去重深读。

报告写到项目根目录 `分析报告_{项目名}.md`，结构照 `references/report_template.md`；字段含义照 `references/ipa_format.md`。

可选层 0：`version_check.py`；standard/deep 可跑 `component_promotion.py`。

---

## 模式 B — update

前置：已有 `分析报告_*.md` + `.extracted_nodes/manifest.json`。

```bash
"<SK>/scripts/rpa.cmd" extract "<project_path>" --force
"<SK>/scripts/rpa.cmd" diff    "<project_path>" --json --out "<project_path>/.extracted_nodes/changed.json"
# 每个变更节点：读 N*.py → 短 Markdown（含 #### 节点 N{n}:）→ patch
"<SK>/scripts/rpa.cmd" patch "<report>" --node <n> --from-file node_N<n>.md
"<SK>/scripts/rpa.cmd" patch "<report>" --meta "分析日期：<date>（增量更新） | 变更节点：N…"
```

| 规则 | |
|------|--|
| 禁止整份报告进上下文重写 | 只用 diff 列表 + 单节点片段 + patch |
| `recommend=incremental`（delta≤5） | 增量 |
| delta>5 / 子流程大变 / 章节断裂 | 改走 analyze |

`diff` 优先用 `previous_manifest.json` **按 `node_id` 比对**，所以增删节点不会让其后所有节点
被误报为变更。只有在没有 `previous_manifest.json` 时才退回 `hash_snapshot.txt`（仅有序号，
此时增删节点会导致大面积误报，命令会打印提示）。`--json` 的每条记录都带 `node_id`。

I/O 变：`trace --direction up|down`。

---

## 模式 C — audit

前置：`.extracted_nodes/` 存在（否则先 extract）。`total_nodes==0` → 退出。

| 参数 | 行为 |
|------|------|
| 默认 | **增量**：只审 `diff` 的 changed/added；无快照则全量 |
| `--full` | 全量 6 维 |
| `--scope security[,…]` | 子集 |

6 个审计维度的 agent prompt 见 `references/audit_swarm.md`。每个维度把结果写入
`<project_path>/audit_findings/*.json` → Merge → `AUDIT_REPORT.md`；
可用 `patch` 给分析报告加 §6（勿整文件重写）。

增量且变更很少时串行 1–2 个维度，勿默认开满 6 路。

### 子代理差异（Claude Code ↔ DSH）

| 上游（Claude Code）写法 | DSH 做法 |
|---|---|
| 用 **Explore** 子代理拆原始 flow JSON | **不做**。原始 JSON 一律交给脚本；确需并行阅读时用 `subagent`，并在 prompt 里明确「只读 `.extracted_nodes` 产物，禁止读原始流程 JSON」 |
| audit「同时启动 6 个 agent」 | 用 `workflow`（一个脚本 fan-out 6 个维度，写回 `audit_findings/*.json`）或 6 个后台 `subagent`；合并步骤单独跑一次 |
| `/rpa-ipa-analyzer --depth standard` 斜杠命令 | DSH **无**该斜杠命令。用自然语言触发，例如「分析这个 RPA 项目，深度 standard」 |

子代理不共享主会话上下文，派发时把**项目绝对路径、模式、深度、产出路径**写进 prompt。

---

## 项目类型（processResult / manifest）

| 主力 | 类型 |
|------|------|
| `script_python_execute` + `log_task` | Data Processing |
| `mouse_single_click` + `browser_inject_js_code` | Web Automation |
| 两者均显著 | Mixed |

## 质量自检

- 未整段贴源码；§2.2 含 `.extracted_nodes/` 引用
- analyze：Mermaid / 参数表 / 附录 B；standard+ 含 §4/§5.3/§5.4
- **Mermaid 图通过 `check-mermaid`（ERROR 0）**；边标签无括号、**节点/子图标签全部带引号**、
  虚线边用 `-. 文字 .->`；图宽 ≤ ~1300px，图有标题与正文说明；定稿前跑过 `check-mermaid --self-test`
- audit：`AUDIT_REPORT.md` 或标 INCOMPLETE
- 脚本输出未见乱码（`��`），命令均通过 `rpa.cmd` / `rpa.sh` 调用
