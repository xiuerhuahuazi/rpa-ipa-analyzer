# 离线打包与核验

在技能目录以外编写 files.json，只列已逐文件审核的相对路径。路径统一用 /。
本技能自身的发布清单如下，复制到其他目标时应按目标实际依赖重新列出。

```json
[
  "SKILL.md",
  "references/contract.md",
  "references/dataflow.md",
  "references/packaging.md",
  "scripts/dataflow.py",
  "scripts/impact.py",
  "scripts/package_skill.py",
  "scripts/plan.py"
]
```

示例从存放技能目录及 files.json 的父目录执行。

```sh
python -X utf8 ipa-to-skills/scripts/package_skill.py ipa-to-skills files.json output.zip
python -X utf8 ipa-to-skills/scripts/package_skill.py ipa-to-skills files.json output.zip --verify
```

- 只接收 SKILL.md 及 scripts、references、assets、agents、evals、fixtures 内的文件。
  目录名和 frontmatter 的普通单行 name 必须一致。拒绝路径跳转、链接、隐藏项、
  若干常见运行产物和大小写重复路径。面向小型源码包，文件内容总量上限 32 MiB。
- 输出放在技能目录外。构建不覆盖已有文件。固定排序、时间和权限，按文件原始字节写入。
  核验时从清单重建期望内容并逐字节比较，不解压待验包。退出 0 表示成功，2 表示失败。
  清单或源文件也被更换时，另与可信发布记录的 SHA-256 比较。
- 清单只限制文件范围，无法判断文件里的业务数据或密钥。逐项审核所有内容，
  禁止将真实案例、项目快照、凭据和个人路径写入公开包及测试。核验前不要运行来源不明的脚本。
- 在空目录解压自己核验过的包，换一个工作目录运行公开入口，用虚构数据检查退出码、
  参数错误和输出。单列各宿主实际测试状态。打包不运行任何脚本，不授权业务操作。
