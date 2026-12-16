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

## 离线验证边界

计划和能力的 validation_mode 仅接受 offline，旧清单省略时沿用离线模式。
authentication 只填类别 none、sso、login、token、session、other 或 unknown（缺省）。
不得填写实际账号、密码、会话、令牌或其获取地址。只要一项涉及认证，整个流程都只做
静态核对和虚构数据模拟，含无需登录的前后步骤。认证情况未知也不连接外部环境。
程序不尝试探测真实认证状态。选择 none 也不会开启生产验证。

成功的计划检查会返回 validation，其中 production 固定为 skipped，
business_tests_run 固定为 0。生产验证跳过项不计入通过率，也不作为待办。
离线用例应分别覆盖无法授权、空结果、部分完成、重复执行，且不得发送或写回真实系统。

## 打包后的验收

1. 使用相同的虚构输入。按业务键对账，随机结果检查唯一性、配额和缺口。
2. 只复制发布清单中的文件，换工作目录执行所有文档命令和非法输入，检查退出码、结果结构及产物。缺依赖必须可定位。
3. 每个目标宿主分别测试正例、相邻任务、缺少参数和拒绝执行的请求。记录自然触发和显式调用的各自分母。
4. 外部操作使用替身验证。预览不写入，确认绑定操作与对象，部分成功只恢复失败项，结果未知先核对。
5. 交付时列出已测项、未测项、允许差异、版本与回退包。公开仓库仅接受逐文件审查过的通用实现与纯虚构输入。
