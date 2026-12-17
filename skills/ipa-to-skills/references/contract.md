# 能力清单与验收

以下只展示结构。替换快照摘要和来源，使用真实输入形成的清单始终留在本地。

```json
{
  "manifest_sha256": "replace-with-inventory-digest",
  "entry": "main.json",
  "validation_mode": "offline",
  "capabilities": [{
    "id": "normalize-label",
    "sources": [{"flow": "sub.json", "node": "transform"}],
    "inputs": ["label"],
    "outputs": ["normalized_label"],
    "placement": "core",
    "effect": "none",
    "authentication": "none",
    "parity": "exact",
    "reason": "只去首尾空白，输出按字符比较",
    "tests": ["空串保持为空", "首尾空白被去除且内部空格保留"]
  }]
}
```

- placement 取 core、connector、host、retain。最后一项记录暂留原流程的步骤与理由。
- effect 取 none、file_read、file_write、remote_read、remote_write。混合操作拆开描述。core 只接收 none。
- remote_write 还要写 authorization、idempotency_key、reconciliation，描述确认范围、防重键和结果不明时如何核对。只填写规则，不填写凭据。运行时仍需实际授权。
- parity 取 exact、invariants、changed、unmeasured，表示逐值对照、按约束对照、有意变化、未测。它是计划目标。参数摘要无法作为 exact 的依据。
- sources 按流程路径和节点 ID 定位。快照字节变化后摘要失效，复核差异再更新，不能只替换摘要绕过检查。

## 从依赖分析起草

指定 `--draft plan.private.json` 会从已验证的本地快照生成草稿，自动绑定入口和快照摘要。
有图缺口或任一文件未通过完整性检查时不生成。只新建文件，目录须已存在。
草稿含流程路径和节点 ID，始终存放在仓库及交付包之外。生成成功不代表通过验收。

1. 按 basis 区分线性分组、单脚本和 manual_review。分支或动态映射等暂不能分组的可达脚本
   单独列出。按实际业务职责拆分或合并，确认后可将候选编号改为稳定业务 ID。
2. 核对 review_sources 中的摘要节点和可达性未知的节点。对会影响业务的步骤补充证据，
   判断是否迁移或留在原流程。没有脚本的应用可能只生成复核清单，需要人工补充能力。
3. 输入输出、影响范围、授权判断、预期结果和测试均由审阅者填写。保留未测项；
   仅在复核完毕后把 review_status 从 draft 改为 reviewed，再使用 --plan 校验。
4. 草稿默认 coverage 为 reachable_code。即使审阅后，遗漏可达代码来源也会校验失败。
   主动只迁移部分能力时使用 selected 并明确记录范围。旧计划缺省沿用 selected；
   对未纳入的脚本使用 --dependencies 检查。覆盖检查不证明业务语义或实际分支已验证。

## 认证与验收环境

authentication 只描述运行时所需的认证类型，可选 none、sso、login、token、session、other
或 unknown（缺省）。不要填写真实账号、密码、会话、令牌或获取地址。由目标宿主在运行时提供授权。

validation_mode 表示计划验收的环境。可选 offline（离线）、staging（预发布）、
production（生产）或 unspecified（尚未确定）。能力项未填写时继承计划值。
新草案及未指定环境的计划使用 unspecified，原有显式 offline 继续有效。
例如，计划可指定 production，纯计算能力可以单独指定 offline，使用 SSO 的连接器继承 production。
既有计划若因开发机缺少环境而填了 offline，请复核后按实际需求更改。

plan.py 返回的 validation.mode 是计划默认值，capability_modes 按能力清单顺序列出各项有效值。
plan.py、impact.py 和构建器都是静态工具。production 为 not_run 只说明本次工具调用没有执行生产验证。
business_tests_run 为 0 只统计计划检查本身。计划和构建结果都不授予执行权限。
真实验收结果另行记录，不能用打包通过代替业务成功。

## 打包后的验收

1. 使用相同的虚构输入。按业务键对账，随机结果检查唯一性、配额和缺口。
2. 只复制发布清单中的文件，换工作目录执行所有文档命令和非法输入，检查退出码、结果结构及产物。缺依赖必须可定位。
3. 每个目标宿主分别测试正例、相邻任务、缺少参数和拒绝执行的请求。记录自然触发和显式调用的各自分母。
4. 离线测试用替身模拟外部操作。具备目标环境与相应授权后，按计划验证真实业务结果。预览不写入，确认绑定操作与对象，部分成功只恢复失败项，结果未知先核对。
5. 缺少环境时可以先交付技能，记录本轮未测原因和后续复测条件，保留目标环境的验证步骤。
6. 交付时列出已测项、未测项、允许差异、版本与回退包。公开仓库仅接受逐文件审查过的通用实现与纯虚构输入。
