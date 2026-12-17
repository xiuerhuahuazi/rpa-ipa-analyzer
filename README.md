# IPA Studio RPA Skills

[English](README.en.md) · [下载 v3.4.1](https://github.com/xiuerhuahuazi/rpa-ipa-analyzer/releases/tag/v3.4.1) · [更新日志](CHANGELOG.md)

从 IPA Studio 项目提取流程，检查哪些脚本从入口可达，再把可复用的规则拆成独立技能。业务逻辑可以共用，Codex 和 MobileWork 各自使用对应的入口说明与元数据。

| 你想做什么 | 从哪里开始 | 得到什么 |
| --- | --- | --- |
| 分析项目、更新报告、审计 | [rpa-ipa-analyzer](skills/rpa-ipa-analyzer/SKILL.md) | 流程快照、节点文件和报告 |
| 拆分能力、评审依赖、评估改动 | [ipa-to-skills](skills/ipa-to-skills/SKILL.md) | 可追溯到源节点的计划和复测范围 |
| 为两个宿主交付同一套规则 | [delivery 构建工具](delivery/README.md) | 两个 ZIP 和一份含 SHA-256 的 build.json |

## 先用虚构数据跑通交付

在仓库根目录使用 Python 3.8+，仅依赖标准库。构建目录必须是新路径。已有产物可直接运行第二条命令核验。

```sh
python -X utf8 delivery/build.py delivery/example .ipa-local/demo
python -X utf8 delivery/build.py delivery/example .ipa-local/demo --verify
```

成功时第二条命令返回 `"verified": true`。分别解压 `codex.zip` 和 `mobilework.zip`，进入各自的 `offline-record-review` 目录，执行同一条命令。

```sh
python -X utf8 scripts/cli.py reconcile assets/compare.json
```

预期 R1 一致、R2 有差异、R3 需人工复核。示例还支持分组汇总和到期清单预览。示例独立构建，故 `plan_checked=false`。文件核验、宿主能否发现技能和业务结果是否正确需要分别验证。

## 从自己的 IPA 项目迁移

1. **抽取快照**。在项目的本地副本上使用下方分析启动器。保留整个 `.extracted_nodes/`，核验需要 manifest 和对应的节点文件。
2. **检查依赖**。从仓库根目录运行下列命令。把示例路径、入口文件名替换为实际值，提前在仓库外建好工作目录。
3. **复核计划**。按[能力清单约定](skills/ipa-to-skills/references/contract.md)核对输入、输出、认证、操作范围与测试。确认后将计划的 `review_status` 改为 `reviewed`，再运行最后一条命令。

```sh
python -X utf8 skills/ipa-to-skills/scripts/plan.py ../work/.extracted_nodes/manifest.json --entry main.json --dependencies
python -X utf8 skills/ipa-to-skills/scripts/plan.py ../work/.extracted_nodes/manifest.json --entry main.json --draft ../work/plan.private.json
# 先人工复核并补全计划
python -X utf8 skills/ipa-to-skills/scripts/plan.py ../work/.extracted_nodes/manifest.json --entry main.json --plan ../work/plan.private.json --dependencies
```

4. **实现与交付**。自行编写并测试可移植的业务核心。按[双目标构建指南](delivery/README.md)在 skill.json 中选择 `capability_ids`，构建和核验均提供 `--manifest` 与 `--plan`。单独分发技能可用[文件清单打包](skills/ipa-to-skills/references/packaging.md)。
5. **界定复测范围**。对照两份完整快照和旧计划，查看直接变化及下游影响。外部模板或规则表有改动时加 `--external-change`。详见[依赖与变更分析](skills/ipa-to-skills/references/dataflow.md)。

```sh
python -X utf8 skills/ipa-to-skills/scripts/impact.py ../old/manifest.json ../new/manifest.json --plan ../work/plan.private.json
```

入口可达只表示存在静态路径。候选分组需要人工判断，无法确认的依赖应单独复核。项目、快照、计划、日志及凭据仅留在本地。

**认证与验收环境分开配置。** SSO、登录、令牌等认证需求应保留在目标技能中。用 `validation_mode` 指定离线、预发布或生产验收。缺少环境时可先交付技能，注明本次未测项，待具备环境和授权后按计划验证。静态检查、打包和核验不会自动发起业务调用。

## 分析技能的三种模式

| 模式 | 触发示例 | 产出 |
|------|----------|------|
| analyze | 「分析这个 RPA 项目」`/rpa-ipa-analyzer --depth standard` | `分析报告_*.md` |
| update | 「更新分析报告」「增量更新」 | 报告局部 patch |
| audit | 「审计」「代码安全检查」 | `AUDIT_REPORT.md` |

## 安装

按需将 `skills/` 下的整个技能目录复制到宿主技能根目录。已有完整快照时可单独安装 `ipa-to-skills`。使用构建工具时需要保留仓库中的 `delivery/` 和 `skills/`。

```bash
git clone https://github.com/xiuerhuahuazi/rpa-ipa-analyzer.git
cd rpa-ipa-analyzer

# Claude Code / Cursor（以下以分析技能为例）
mkdir -p ~/.claude/skills/rpa-ipa-analyzer
cp -r skills/rpa-ipa-analyzer/* ~/.claude/skills/rpa-ipa-analyzer/

mkdir -p ~/.cursor/skills/rpa-ipa-analyzer
cp -r skills/rpa-ipa-analyzer/* ~/.cursor/skills/rpa-ipa-analyzer/
```

Codex / OpenClaw：分析技能复制 `skills/rpa-ipa-analyzer/*`，再分别加上 `platforms/codex/codex.yaml` 或 `platforms/openclaw/skill.yaml`。

DSH：复制 `skills/rpa-ipa-analyzer/*` 到 DSH 的技能根 —— 全用户 `~/.agents/skills/rpa-ipa-analyzer/`，或仅单个工作区 `<workspace>/.agents/skills/rpa-ipa-analyzer/`（rank 更小，覆盖用户级）。DSH 会自动发现，无需重启。细节见 `skills/rpa-ipa-analyzer/DSH.md` 与 `platforms/dsh/dsh.yaml`。

也可：`npx skills add xiuerhuahuazi/rpa-ipa-analyzer --skill rpa-ipa-analyzer`（若 CLI 已索引本仓）。

**迁移**：删除旧的 `~/.claude/skills/rpa-ipa-update` 与 `rpa-ipa-audit` 目录。

## 分析项目

```bash
cd /path/to/your-ipa-project
SK=~/.claude/skills/rpa-ipa-analyzer

# 统一走启动器：自动解析 Python 3.8+ 并附加 -X utf8（Windows 用 scripts\rpa.cmd）
sh "$SK/scripts/rpa.sh" extract  .
sh "$SK/scripts/rpa.sh" skeleton . --depth standard

# 编辑 .extracted_nodes/N*.py 后写回流程 JSON
sh "$SK/scripts/rpa.sh" apply . --dry-run          # 预览
sh "$SK/scripts/rpa.sh" apply . --node 55          # 指定节点
# sh "$SK/scripts/rpa.sh" apply .                  # 只写 hash 有变更的节点

# Agent：
#   "/rpa-ipa-analyzer --depth standard ."     全量分析
#   "/rpa-ipa-analyzer 更新分析报告"            增量（模式 update）
#   "/rpa-ipa-analyzer 审计 ."                 审计（模式 audit）
```

> **不要**直接写 `python3 $SK/scripts/extract_nodes.py`。一是机器上可能没有可用的系统
> Python（Windows 上 `python` / `python3` 常是 Microsoft Store 桩，执行即 `exit 9009`）；
> 二是不加 `-X utf8` 时 Windows 会用 GBK 写 stdout，中文节点名会以乱码进入 Agent 上下文，
> **且退出码仍为 0**，报告会静默错乱。启动器同时解决这两点。

## 目录结构

```
rpa-ipa-analyzer/                 # GitHub 仓库
├── skills/
│   ├── ipa-to-skills/            # 能力设计与验证
│   └── rpa-ipa-analyzer/         # 分析技能
│       ├── SKILL.md              # analyze | update | audit
│       ├── DSH.md                # DSH 适配说明
│       ├── VERSION
│       ├── scripts/              # extract/list/stats/trace/compare/diff/skeleton/patch/apply
│       │   ├── rpa.cmd           # 跨平台启动器（Windows）
│       │   └── rpa.sh            # 跨平台启动器（POSIX）
│       └── references/
├── docs/superpowers/specs/       # 设计规格（含 apply）
├── delivery/                     # 双目标构建与虚构样例
├── tests/                        # 运行 python -m unittest discover -s tests -v
├── evals/                        # 回归测试
├── platforms/                    # Codex / OpenClaw / DSH 适配
├── README.md
├── CHANGELOG.md
└── LICENSE
```

## 运行要求

需要从已审脚本生成两个目标包时，见[双目标构建与验收](delivery/README.md)。
仓库提供虚构的字段核对、分组汇总、到期提醒预览样例，并以独立解压的包进行回归。

- Python 3.8+（标准库）
- 分析自己的项目时需要 IPA Studio 项目（`project.json` + 流程 JSON）

## 许可证

MIT — 见 [LICENSE](LICENSE)
