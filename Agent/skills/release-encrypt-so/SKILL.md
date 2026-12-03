---
name: release-encrypt-so
description: 使用 AxProtector 批量加密发布目录中的 .so，核对加密结果并使用许可证进行实际项目运行测试。
---

# 加密共享库

独立执行前先确认项目和客户，再读取本次[发布配置](../project-release/references/configuration.md)的 `encrypt`，并按[实际运行测试](../project-release/references/run-test.md)确认测试项目地址。主技能已确认时沿用本轮配置和测试地址。

按[发布产物和日志](../project-release/references/release-output.md)保存本步产物并记录结果。

1. 确认 `.so` 输入目录、新的加密输出目录、可用的 AxProtector 路径和本产品的许可证代码。按本步配置的文件规则准备输入，并参考[原有发布说明](../project-release/references/legacy-release.txt)核对本技能脚本中的加密参数。
2. 从有授权的加密环境调用本技能的 `scripts/encrypt_so_tree.py --src_root <输入目录> --output_root <新目录> --ax <工具路径>`。核对参与加密的 `.so` 清单、成功数及失败数，确认各输出与本次加密记录对应。
3. 按共用测试规则验证加密目录，返回加密产物目录、加密结果和实际运行结果。
