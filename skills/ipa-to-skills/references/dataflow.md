# 变量依赖与能力边界

从已脱敏的快照运行，使用真实的入口相对路径替换示例。分析只看控制流连线和显式脚本映射，
不执行源脚本，不解释表达式，不访问认证或业务系统。

```sh
python -X utf8 "/skills/ipa-to-skills/scripts/plan.py" "/work/.extracted_nodes/manifest.json" --entry main.json --dependencies
python -X utf8 "/skills/ipa-to-skills/scripts/plan.py" "/work/.extracted_nodes/manifest.json" --entry main.json --dependencies --plan "/work/plan.private.json"
```

## 读懂结果

先检查 gaps 和文件完整性。dependencies.inputs 中每一项代表一个已验证脚本的输入槽。
flow 和 reader 定位节点，input_slot 从 1 开始，按快照 input_vars 中的字段顺序计数。
writers 列出同一流程中可能提供该输入的节点及其 output_vars 序号。槽号只对本次快照有效。
输出省略映射名称和参数值，但路径和节点标识仍需保密。

| status | 含义 | 复核动作 |
|---|---|---|
| from_entry | 沿连线回溯到流程入口，未发现本流程写入 | 确认调用方传参、全局参数或默认值 |
| single_writer | 所有可追溯路径上的最近写入来自同一节点 | 核对输入输出类型和异常行为 |
| multiple_writers | 分支有不同的最近写入者 | 每条分支各准备样例 |
| conditional | 既可能由节点写入，也可能直接来自入口 | 检查跳过赋值或首次循环时的默认值 |
| unknown | 不支持的映射、摘要节点、未验证节点或控制流缺口 | 查阅本地脱敏证据，禁止推断等价 |

例如入口先写入变量，后续步骤覆盖它，末端只引用最近一次写入。
如果两个分支都写入同一变量，汇合处列出两个来源。如果只有一个分支写入，
另一条直接通往入口，entry_possible 为 true。循环中某个节点也可能读到自己的上轮输出。

## 划分能力

- candidates 只提供脚本级候选。linear_dependency 表示存在直接、单来源、无分叉的线性依赖，
  individual_script 表示单独评估。必须先复核业务意图、外部影响和授权边界，再决定是否组合。
  不能据此认定脚本是纯函数，或将每个脚本直接发布为独立技能。
- review 列出可达但暂不自动分组的节点。图存在缺口时不生成候选。条件、脚本内部副作用、
  隐式全局变量以及跨流程参数没有被证明。不同流程的同名映射互不关联。
- 只跟踪 Python 和 JavaScript 结构化节点中形如标识符的显式映射。使用同一变量的
  多个输出槽、动态表达式、嵌套块、未建模控制节点及子流程调用均需人工核对。
  分支结果是静态可能性，具体条件可能排除部分路径。
- 与 --plan 合用并通过计划结构校验时，boundaries.links 的 from、to 是 capabilities
  中从 1 开始的位置。用对应槽号设计接口对照样例。多个能力引用同一来源时会列出可能的组合。
  unassigned 列出未被计划引用的可达代码节点。遗漏项供复核，不会自动改写计划或改变退出码。
- 来源变化时重新核对快照摘要、覆盖关系与依赖边界。按业务结果决定保留、拆分或合并。
  所有实际授权和生产验证均在此工具职责之外。
