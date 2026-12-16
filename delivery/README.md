# 双目标离线交付

使用标准库 Python 3.8+，从仓库根运行。构建只读取已审文件，不执行输入项目脚本。
示例完全虚构，包含字段比对、按组汇总、到期清单预览。它没有真实取数或外部操作能力。

```sh
python -X utf8 delivery/build.py delivery/example .ipa-local/demo
python -X utf8 delivery/build.py delivery/example .ipa-local/demo --verify
python -X utf8 -m unittest discover -s tests -p test_delivery.py
```

输出目录必须为新路径。生成 codex.zip、mobilework.zip 及 build.json。相同输入复核时用 --verify；
它在内存中重建期望结果并核对三个文件，不解压外来文件。每个包各有一个以技能名命名的根目录。
Codex 使用 agents/openai.yaml，MobileWork 使用 SKILL.md 中的 metadata。二者使用相同的脚本与样例。
测试在临时目录中调用两个示例包，验证输出、异常、重复运行及输入不变。格式校验、
宿主发现和模型选用须单独验证。宿主启动与安装不会自动发生。

## 接入自己的流程

1. 在仓库外准备已审目录。按 example/skill.json 提供名称、标题、摘要、触发描述、
   使用说明和显式文件清单。summary 长度为 25 到 64 个字符。预先编写并核对 scripts/cli.py
   与适用的脱敏样例，文件限于 scripts、references、assets、fixtures 和 evals。
2. 由 IPA 迁移时在 skill.json 中增加 capability_ids 数组。传入
   `--manifest 路径 --plan 路径`，生成和核验使用相同的参数。要求旧计划已复核
   （review_status 为 reviewed），且所选能力都能定位到已核验来源，认证为 none，
   仅含无副作用或本地读写操作。保留在原流程、授权不明和远程动作不能通过这个构建入口。
   未绑定计划的独立样例在 build.json 中明确标为 plan_checked=false。
3. 独立审核生成物。计划检查只确认来源、结构和声明，不能证明自定义代码遵守声明。
   不将工作目录、真实案例、凭据、内部地址、计划或日志上传。不要运行未审脚本。
4. 先对照本地已核准业务基准，再在隔离目录用目标宿主的校验器分别验证。涉及认证的流程
   整体只用虚构输入和离线模拟。实际发送、签署及生产验证均不属于交付检查。
5. 发布前另存上一份验证通过的包和 build.json。要回退时切回旧包及对应配置，重新核验；
   不覆盖历史输出，未知回执需要对账，禁止自动重发。
