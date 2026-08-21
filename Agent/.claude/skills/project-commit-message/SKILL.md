---
name: project-commit-message
description: 为当前代码库生成简洁的提交信息。用于 Codex 需要起草、检查或改进 git 提交信息的场景，尤其是在提交前需要先向用户确认提交信息时使用。采用精简的 Conventional Commits 风格，只包含 header 和 body。
---

# 提交信息

使用本技能为当前代码库或工作区起草提交信息。

## 格式

提交信息只包含 `header` 和 `body`：

```text
<type>(<scope>): <summary>

<body>
```

如果 `scope` 不清晰或没有必要，可以省略：

```text
<type>: <summary>

<body>
```

不要添加 footer。不要添加 `Co-authored-by`，除非共同作者是真人且用户明确要求添加。

## Header

Header 必须使用英文。`type`、`scope`（如有）和 `summary` 都不得使用中文或中英混写；中文说明统一放在 body 中。

使用以下 header 格式：

```text
<type>(<scope>): <summary>
```

从以下类型中选择一个：

- `feat`：新增或扩展用户可感知的功能
- `fix`：修复错误或不符合预期的结果
- `refactor`：调整内部实现，但不改变预期行为
- `docs`：仅修改文档
- `test`：新增或更新测试
- `perf`：提升性能
- `chore`：维护任务、工具或非用户可感知的项目配置变更
- `build`：打包、依赖或构建配置变更
- `ci`：自动化流程或 CI 配置变更

`summary` 要简洁、具体；在可行时尽量控制在 72 个字符以内，并使用英文祈使语气，例如 `fix: handle empty review rows`。

## Body

除非用户要求其他语言，body 使用简洁中文。

body 用来说明：

- 改了什么
- 为什么要改
- 是否有用户可感知的影响，或值得说明的验证结果

body 保持简短。普通提交使用一到两个段落即可；只有在改动包含多个明确要点时才使用项目符号。

## 流程

在执行提交之前，先向用户给出拟使用的提交信息，并等待用户确认。

根据改动起草提交信息时：

1. 判断本次改动的主要目的。
2. 选择最准确、范围最小的 `type`，并按需填写 `scope`。
3. 写出直接清晰的英文 header，检查其中没有中文或中英混写。
4. 在 body 中使用简洁中文说明原因和影响，避免堆砌实现细节。
