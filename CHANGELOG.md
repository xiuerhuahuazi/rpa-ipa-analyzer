# Changelog

## Unreleased

## 3.4.1 (2026-12-17)

### Fixed
- 将验收目标与运行时认证方式分开。计划及单项能力可选择离线、预发布、生产或待确定环境。
- 已复核的认证连接器可参与双目标构建，继续检查远程写入的授权、防重与回执核对声明。
- 静态工具用 not_run 表示本次未执行生产验证。build.json 更新为格式 2，并保留格式 1 的核验能力。

## 3.4.0 (2026-12-17)

### Added
- 新增 delivery 构建工具。可从同一份已审源文件分别生成 Codex 与 MobileWork 技能包，核验包内容与摘要。附虚构的记录核对、分组汇总和到期预览示例。
- 新增两份完整快照间的变更影响检查，区分直接变更、下游复核与单纯序号变化。
- `ipa-to-skills` 可从已核验的依赖分组生成待审计划，默认检查可达脚本覆盖，并保留原有局部迁移模式。
- `ipa-to-skills` 新增可选的变量依赖分析、脚本分组建议及计划边界检查，支持按分支追溯写入来源。
- 迁移方案支持全流程离线验证范围和认证类别。生产验证跳过项单独报告。
- 按逐项审核的清单生成可复现 ZIP，并在独立解压目录测试技能公开入口。
- 可独立安装的 `ipa-to-skills`，支持本地文件完整性、入口可达性和能力迁移计划校验。新增纯虚构数据回归。

### Fixed
- 将分析技能的触发条件统一保留在 description，移除部分宿主不接受的重复字段 whenToUse。
- 启发式节点现在写出字段摘要文件。manifest 记录文件类型、内容摘要、缺失流程及连线收集状态。

## 3.3.4 (2026-11-17)

> 本版把此前 Unreleased 的 DSH 适配、`mapping` / `remove-node` 与 3.3.2–3.3.4 的图表检查、嵌套流程块修复一并发布；`VERSION` 与 `platforms/dsh/dsh.yaml` 同步到 3.3.4。

### Added
- **`check-mermaid` 报告图表静态检查**（`scripts/_extract/mermaid.py` + `references/mermaid_check.md`）：边标签里的 `( ) [ ] { } ;`、节点/子图标签未加引号、`-.文字.->` 形式的虚线边、围栏未闭合等判 **ERROR**；`--strict` 连 WARN 一起清零；`--self-test` 内置 12 条回归用例。起因是两次真实事故：`-->|int(total) != 0|` 与 `G1[…(…)]` 在 mermaid 11.17.2 / 12.2.0 上都报 `Parse error ... got 'PS'`，**整张图不渲染而正文一切正常**，纯文本检查发现不了（第二次事故正是 3.3.2 的检查器漏检放行的）
- **DSH 平台适配**：`platforms/dsh/dsh.yaml` + `skills/rpa-ipa-analyzer/DSH.md`；技能正文改用 `<SK>` 约定（DSH 不替换 `{SKILL_ROOT}` 占位符，只注入技能基目录）
- **跨平台启动器 `scripts/rpa.cmd` / `scripts/rpa.sh`**：自动解析 Python 3.8+ 解释器（`$RPA_IPA_PYTHON` → 项目虚拟环境 → PATH → `py -3`，逐个校验版本），并固定附加 `-X utf8`
- **`extract_nodes.py mapping`**：补丁节点入/出参映射与流程 `global_vars`。`apply` 明确不改这些字段，此前只能手写脚本。出参映射的 value 必须是该流程已登记的 `global_vars` key，否则直接失败（`--ensure-global-var` 可顺手补登记）；入参映射 value 既不在 `global_vars` 也不在 `globalParams.json` 时告警
- **`extract_nodes.py remove-node`**：删除孤立死节点。默认**拒绝**删除仍被引用的节点并列出全部引用（edges + 其它节点字段中的 id），确认后才需 `--force`
- **`evals`: `patch_operations`** 用例：在 golden baseline 的临时副本上端到端验证上述两个子命令，并断言「声明未登记的出参会被拒绝」「仍被引用的节点不会被删」

### Fixed
- **`_extract/flows.py`：嵌套流程块只展开一层** —— `block_data["blocks"]` 读出来却从未递归，二级及更深块内的节点**整块漏抽**（实测某真实项目 `manifest` 只报 98 个节点，而流程 JSON 实有 241 个／业务 213 个，业务核心整块缺失）。改为按 `blocks[]` 递归整棵块树、`visited` 防环，块名解析走「节点首个 property → 块 `name` → 块 id」兜底链。同一项目重抽后 98 → **214** 节点
- **`_extract/manifest.py`：文件名里的所属块改名** —— 原先按 12 字符截断**整条层级路径**，二级块会得到 `_流` 这类不可读后缀；改为只取 `parent_block` 最内层块名（`parent_block` / `flow_file` 仍保留 `::` 全层级）
- `_extract/manifest.py`：抽取出的 `N*.py|js` 在 Windows 上被写成 **CRCRLF**（文本模式写把代码里已有的 `\r\n` 又翻译了一次）。读回时 `\r\r\n` 会折叠成 `\n\n`，于是**正常的「extract → 编辑 → apply」回路会把成倍空行写回流程 JSON**。改为 `newline=""` 写入。实测某节点 808 处 `\r\r\n` 归零，且未编辑时 `apply` 正确全部按 hash 跳过
- `diff_nodes.py`：按 `seq` 比对，导致增删一个节点后其后所有节点都被误报为「代码变更」。现优先用 `previous_manifest.json` **按 `node_id`** 比对；实测同一场景由「delta=4」变为准确的「删除 1 / delta=1」。旧快照缺 id 时退回原逻辑并打印提示。`--json` 每条记录新增 `node_id`，顶层新增 `basis`
- `evals_runner.py`：① `subprocess(..., text=True)` 用本地编码解码子进程输出，在 zh-CN Windows 上遇到中文即 `UnicodeDecodeError`（CI 在 Linux 上碰不到）—— 改为显式 `encoding="utf-8"`；② 自身 stdout 未固定编码，中文结果在 Windows 上乱码 —— 启动时 `reconfigure(encoding="utf-8")`
- `generate_skeleton.py`：`§1.1` 的 mermaid 节点标签原先不加引号（`Main --> xxx[流程名]`），流程名含括号/斜杠时整图解析失败；改为一律 `Main --> xxx["流程名"]`，并在写盘后跑一次静态自检
- `generate_skeleton.py`：`globalParams.json` 为**顶层数组**时 §3.1 参数表恒为空（原实现只处理 dict 形态）。现在数组与 dict 两种形态都支持
- `SKILL.md`：`description` 中含 ASCII 冒号+空格（`Modes: `），在严格 YAML 解析器下是非法标量，会导致技能**静默不加载**（DSH 实测：`Nested mappings are not allowed in compact mappings`）。改为全角写法 —— **上游 3.3.1 的 description 同样存在该问题**
- `extract_nodes.py trace`：变量血缘三个缺陷 —— ① 种子只匹配脚本内变量名，导致 `trace OutputPath` / `out_workpath` 这类**流程变量名**查询恒为空；② 上游方向把途经的全部祖先误标为「生产者」；③ 不跨流程，跨子流程时下游恒为空。现按两个命名空间匹配、只标注真正的生产者/消费者、并给出跨流程桥接提示与同流程血缘链

### Changed
- `SKILL.md`：新增「Mermaid 铁律」章节——边标签禁 `( ) [ ] { } ;` 且不要用引号包裹、节点/子图标签一律加引号、虚线边带文字只允许 `-. 文字 .->` 或 `-.->|文字|`、单图宽度 ≤ ~1300px（节点 >20 或 `LR` >12 就拆图）、`stateDiagram` 用 `state "文案" as s0` 别名、定稿前 `check-mermaid` 必须 exit 0；`references/report_template.md` 与 `DSH.md` 同步
- `SKILL.md`：Token 铁律新增「**块可多层嵌套，级数不设限**」，写明 `parent_block` 用 `::` 拼层级、落盘文件名只取最内层块名，并强调**重抽会重排序号**——`apply --node N` 与报告里的 N 号一律以当前 `manifest.json` 为准
- `SKILL.md`：新增「第 0 步：解释器与调用」，统一改用启动器调用；补充「子代理差异（Claude Code ↔ DSH）」；新增 `mapping` / `remove-node` 用法与 `diff` 比对基准说明
- `apply` / `mapping` / `remove-node` 的写盘改为 `newline=""`，行尾风格在 Windows 与 Linux 上一致
- `evals_runner.py --all` 现在会快照并还原 `component_usage_counts.json` 与 golden fixture 目录，跑完不再弄脏工作区，可重复执行
- 版本 **3.3.1 → 3.3.4**（`VERSION` / `SKILL.md` / `platforms/dsh/dsh.yaml`）

---

## 3.3.0 (2026-08-10)

### Added
- **`extract_nodes.py apply`**：将 `.extracted_nodes` 中编辑后的 `N*.py|js` 精准写回对应 flow JSON 节点（`python_script` / `js_code`）
- **`scripts/_extract/apply.py`**：剥离 `@node` 头、hash 比对、`--dry-run` / `--node` / `--file` / `--force`、写前 `bak_apply_*` 备份
- Spec：`docs/superpowers/specs/2026-08-10-extract-nodes-apply.md`

### Changed
- `SKILL.md`：Token 铁律增加「改代码走 apply」；版本 **3.3.0**

- 版本 **3.3.1 → 3.3.4**（`VERSION` / `SKILL.md` / `platforms/dsh/dsh.yaml`）

---
## 3.2.0 (2026-07-28)

### Breaking Changes
- **单一技能**：移除独立安装的 `rpa-ipa-update` 与 `rpa-ipa-audit`；增量更新与审计并入 `rpa-ipa-analyzer` 的 **update / audit** 模式
- **仓库布局**：`rpa-ipa-analyzer/` → `skills/rpa-ipa-analyzer/`（对齐热门 skill 仓 `skills/` 约定）
- **删除** `SKILL_audit.md` 与顶层 `rpa-ipa-update/`；安装只需复制一个目录
- 触发词仍可用「更新分析报告」「审计」，但应调用 **`/rpa-ipa-analyzer`**，不再使用 `/rpa-ipa-update` / `/rpa-ipa-audit`

### Migration
1. 删除 `~/.claude/skills/rpa-ipa-update`、`~/.claude/skills/rpa-ipa-audit`（及 Cursor 对应目录）
2. `cp -r skills/rpa-ipa-analyzer/* ~/.claude/skills/rpa-ipa-analyzer/`

### Changed
- `SKILL.md`：统一 describe 三种模式与触发路由
- `evals_runner.py` / README / CLAUDE.md / Issue·PR 模板：路径与技能列表更新
- `audit_swarm.md`：触发说明改为模式 C

- 版本 **3.3.1 → 3.3.4**（`VERSION` / `SKILL.md` / `platforms/dsh/dsh.yaml`）

---
## 3.1.0 (2026-07-28)

### Added
- **Token 优化流水线**：`extract` → `skeleton` → LLM 润色；增量用 `diff` + `patch`
- **`scripts/diff_nodes.py`** / CLI `extract_nodes.py diff`：对比 `hash_snapshot` / `previous_manifest`，输出 changed.json
- **`scripts/patch_report.py`** / CLI `patch`：按 `#### 节点 N{n}` 锚点外科手术式更新报告（禁止整文件重写）
- **`scripts/generate_skeleton.py`** / CLI `skeleton`：无 LLM 生成报告结构骨架（§1/§3/附录B/节点索引）
- **`scripts/_extract/snapshot.py`**：`extract --force` 自动保存 `previous_manifest.json` + `hash_snapshot.txt`
- **审计默认增量**：`SKILL_audit.md` 默认只审计 hash 变更节点（`--full` 全量）

### Changed
- **SKILL.md 重写为 extract-first**：禁止 LLM 读原始 multi-MB flow JSON；§2.2 代码外置（路径+hash）；按需加载 references
- **rpa-ipa-update**：改为调用 `diff`/`patch`，去掉内联大段对比 Python
- **report_template.md**：§2.2 去掉「必须贴代码片段」，改为文件引用规则
- **quick 模式**：同样先 extract+skeleton（确定性、省 token），不再让 LLM 手拆 JSON

### Fixed
- `generate_skeleton.py` 兼容 `processResult.json` 为 list 的形态
- hash_snapshot 使用 `sort_keys`，避免变量映射假阳性 diff

- 版本 **3.3.1 → 3.3.4**（`VERSION` / `SKILL.md` / `platforms/dsh/dsh.yaml`）

---
## 3.0.1 (2026-06-24)

### Added
- **`.github/` CI/CD 基础设施**：GitHub Actions CI（Python 3.8–3.12 矩阵 + evals + 语法检查）、Release Drafter 自动发布草案
- **Issue/PR 模板**：中文 Bug 报告模板、功能请求模板、PR 模板（含破坏性变更检查清单）
- **CODEOWNERS**：核心文件审查自动分配

### Fixed
- **Python 3.8 兼容**：`core.py` 中 `str.removesuffix()` → `str.replace()`（3.8 不支持 removesuffix）
- **CI 路径适配**：使用 `find` 自发现脚本路径 + `GITHUB_WORKSPACE` 环境变量，不再硬编码路径
- **跨平台支持**：`evals_runner.py` 中 `python.exe` → `sys.executable`

### Changed
- **`.gitignore`**：允许 `evals/golden/baseline_project/.extracted_nodes/` 入库，CI 无需运行时生成 golden manifest
- **`evals_runner.py`**：`run_extract` 失败时输出完整诊断信息 + 修复指引
- **release-drafter**: 移除 PR 触发器（避免在非 main 分支触发），优化 release 模板格式

- 版本 **3.3.1 → 3.3.4**（`VERSION` / `SKILL.md` / `platforms/dsh/dsh.yaml`）

---
## 3.0.0 (2026-06-23)

### Breaking Changes
- **SKILL.md 架构重写**：7 个 Phase → 4 个能力层模型（层0自校准→层1项目建模→层2代码与业务分析→层3产物生成）。新旧对照见设计文档
- **extract_nodes.py 模块拆分**：单文件 581 行拆为 10 个模块（`scripts/_extract/`），CLI 入口改为子命令体系（`extract`/`list`/`stats`/`trace`/`compare`）。旧调用语法 `extract_nodes.py <path>` 需改为 `extract_nodes.py extract <path>`
- **manifest.json schema 升级到 2.0**：新增 `edges` 字段和 `_schema_version`，旧 manifest 不兼容新 trace 子命令
- **`references/design_patterns.md` 删除**：被 `patterns_universal.md`（通用 Checklist 模式）+ `patterns_domain.md`（领域参考案例）替代

### Added
- **三级分析深度**：quick（宏观架构，不运行 extract_nodes）/ standard（完整分析，默认）/ deep（含 6 维并行审计）。自然语言识别（"快速概览"/"深度分析"）+ 规模自动判定（>=500 节点推荐 quick）
- **独立审计命令 `/rpa-ipa-audit`**：`SKILL_audit.md`，审计作为 opt-in 重型操作，零默认成本
- **edges 收集与变量血缘追踪**：`extract_nodes.py` 新增 `edges` 收集（`manifest.json` 中 3372 条边）+ `trace` 子命令（BFS 追踪变量从生产者到消费者）
- **`@desc` 自动填充**：`headers.py` 新增 `_auto_desc()`，提取的代码文件不再使用 `[待补充]` 占位符，自动生成含依赖/I/O/模式的有意义描述
- **通用设计模式 Checklist 格式**：`patterns_universal.md`（5 个 UP-0X 模式，Must/Should 条件）+ `patterns_domain.md`（5 个领域参考案例）
- **component_usage_counts.json confidence 系统**：每个组件附带 confidence（low/medium/high）+ 废弃清理提示
- **promotion_config.json**：升级策略可配置（any_domain/global_only/cross_domain）
- **evals 回归测试框架**：golden manifest diff + assertions.py + evals_runner.py（50/50 PASS）

### Changed
- **extract_nodes.py**：新增 `list`/`stats`/`trace`/`compare` CLI 子命令
- **report_template.md**：新增 §6 自动化审计章节、深度标注、章节↔层映射表、设计模式表格
- **ipa_format.md**：组件表从 7 行扩展到 40+ 行，按 Excel/浏览器/UI交互/UI检测/文件操作分类
- **rpa-ipa-update**：同步 v3.0.0 — CLI 子命令语法、快照格式扩展（含 input_vars/output_vars）、变量变化检测（Step 3）、trace 子命令用于连锁影响追踪（Step 5）

### Fixed
- 启发式节点不再落盘独立 `.heuristic.json` 文件（2815→0，数据全量在 manifest.json 中）
- `extract_node_meta` 清理 16 个空 elif 分支（TODO 桩），统一走启发式回落
- `KNOWN_COMMON_NODE_IDS` 死代码删除（node_id 跨项目命中率 0/3123）
- `BOILERPLATE_PATTERNS` / `JS_CATEGORY_PATTERNS` / `STORAGE_UTILS_SIGNATURE` 硬编码删除
- `@desc: [待补充]` 占位符修复为自动生成（308 文件零残留）
- `component_usage_counts.json` 73 组件全部 promote 或标记 confidence

### Removed
- `references/design_patterns.md`（14 个混排模式 → 被通用/领域分离替代）
- `scripts/_cli/`（空目录 — 子命令逻辑内联在 extract_nodes.py dispatch 中）
- `.heuristic.json` 独立文件输出（仅保留 manifest.json 中的全量索引）

- 版本 **3.3.1 → 3.3.4**（`VERSION` / `SKILL.md` / `platforms/dsh/dsh.yaml`）

---

## 2.0.0 (2026-06-16)

### Breaking Changes
- **目录重组**：`SKILL.md`、`scripts/`、`references/`、`evals/` 从根目录移入 `rpa-ipa-analyzer/` 子目录
- 安装路径变更：`cp SKILL.md` → `cp rpa-ipa-analyzer/SKILL.md`（详见 README.md）

### Added
- **新增 `rpa-ipa-update` 增量更新技能**：代码变更后仅重分析变更节点，局部更新报告而非全量重建
  - 基于 `code_hash` 机制精确定位变更节点
  - `.extracted_nodes/manifest.json` + `hash_snapshot.txt` 快照对比
  - 变更→报告章节映射表（§2.2/§3/§4/Appendix B）
  - 增量 vs 全量自动判断（≤5节点增量，>5节点建议全量）
- 新增顶层 `README.md` 覆盖双技能安装与使用说明

### Changed
- **Token 优化**：4 个核心文件总 Token 消耗从 ~7,700t 降至 ~3,460t（节省 55%）

## 1.1.0 (2026-05-26)

- Excel input file sheet/row detection
- Enhanced report Section 3.1 and Section 4.5
- Added Phase 1.1: Excel Input File Detection

## 1.0.0 (2026-05-12)

- Initial release: IPA Studio RPA project analysis with Mermaid flowcharts
- Python/JS code extraction, functional tagging, JS classification
- Recursive block traversal, UI node extraction, cross-project deduplication
- 14 RPA design patterns documented
