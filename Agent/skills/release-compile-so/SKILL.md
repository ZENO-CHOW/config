---
name: release-compile-so
description: 使用 Cython 把发布项目的 Python 模块编译成 Linux .so，保留运行所需入口和资源，并进行实际项目运行测试。
---

# 编译共享库

独立执行前先确认项目和客户，再读取本次[发布配置](../project-release/references/configuration.md)的 `compile`，并按[实际运行测试](../project-release/references/run-test.md)确认测试项目地址。主技能已确认时沿用本轮配置和测试地址。

按[发布产物和日志](../project-release/references/release-output.md)保存本步产物并记录结果。

1. 确认待编译目录、Linux 构建环境、目标 Python 版本、新的输出目录以及编译后需要保留的入口和非代码文件。按本步配置的文件规则准备输入，核对脚本的 `--copy-exts`、`--exclude-dirs` 和 `--exclude-init`。
2. 调用本技能的 `scripts/release_to_cython.py --src <编译工作副本> --dest <新目录>`。配套的 `scripts/wibuixap.h` 随脚本提供。脚本会在其输入目录生成 C 文件，可用编译工作副本保留前一阶段的产物。核对脚本交互提示的输入、输出及选项后继续。
3. 确认输出包含本次应生成的 `.so`、入口及所需资源。从输出目录执行实际运行测试，返回编译产物目录和测试结果。
