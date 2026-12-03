---
name: release-copy-project
description: 将一个明确的项目源目录按发布版本的文件规则复制到独立的新目录，并运行实际项目测试。适用于单独准备发布副本或完整发布的第一步。
---

# 复制发布项目

独立执行前先确认项目和客户，再读取本次[发布配置](../project-release/references/configuration.md)的 `copy`，并按[实际运行测试](../project-release/references/run-test.md)确认测试项目地址。主技能已确认时沿用本轮配置和测试地址。

按[发布产物和日志](../project-release/references/release-output.md)保存本步产物并记录结果。

1. 确认项目源目录、发布目录下本步使用的新目录，以及应保留的入口、依赖、资源和部署配置。
2. 调用本技能的 `scripts/release.py --src <项目源目录> --dest <新目录> --config <本轮选定的配置>`。本次直接选用内置规则时也可传入 `--edition`。若目标已存在，使用新的目标路径或由用户明确决定如何处置旧产物。
3. 从复制目录实际运行项目测试，通过后返回该目录及测试结果。
