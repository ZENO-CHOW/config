---
name: release-obfuscate-names
description: 混淆发布副本中的 Python 脚本和目录名称并更新引用，生成混淆副本并进行实际项目运行测试。
---

# 混淆脚本名称

独立执行前先确认项目和客户，再读取本次[发布配置](../project-release/references/configuration.md)的 `obfuscate`，并按[实际运行测试](../project-release/references/run-test.md)确认测试项目地址。主技能已确认时沿用本轮配置和测试地址。

按[发布产物和日志](../project-release/references/release-output.md)保存混淆目录和映射文件，并记录结果。

1. 确认输入目录、新的输出目录，以及部署、测试或外部服务依赖的保留名称。按本步配置的文件规则准备输入。
2. 调用本技能的 `scripts/obfuscate_names.py --project <输入目录> --copy-to <新目录> --map-out <目录外的映射文件>`。用 `--keep` 按名称保留，用 `--keep-paths` 按相对路径保留。后者用于保护固定文件路径和整棵资源目录。保留原名的 Python 文件仍会更新对其他文件的引用。按项目配置传入其余选项，可先用 `--dry-run` 核对名称和引用改写。
3. 检查改写警告和项目外部引用。从新目录执行实际运行测试。返回混淆目录、内部映射文件位置及测试结果，发布包排除映射文件。
