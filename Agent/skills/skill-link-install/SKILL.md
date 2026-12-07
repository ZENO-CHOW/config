---
name: skill-link-install
description: 用户显式调用时，将已有的 Codex 技能通过目录软链接安装到指定的 Windows 目录，支持单个技能和批量安装。
---

# 用软链接安装 Codex 技能

仅在用户主动调用 `$skill-link-install` 时使用。

1. 根据请求确定每个技能的源目录和安装目录。仓库已有技能通常位于 `D:\python\config\Agent\skills`。用户指定目录时直接使用。用户只要求用户级安装时，使用 `$env:CODEX_HOME` 下的 `skills`，未设置时使用 `$HOME\.codex\skills`。
2. 使用包含 `SKILL.md` 的技能源目录。若主技能通过 `../<技能名>/SKILL.md` 引用同级子技能，并且用户要求安装这套技能，把这些子技能一并传给脚本。将整个技能目录作为链接目标，使 `agents/`、`references/` 和 `scripts/` 随源文件一起可用。若任务还涉及把本地技能内容迁入仓库，按 `skill-sync-to-config` 的流程先完成迁移。
3. 在 PowerShell 中调用 [Install-SkillLinks.ps1](scripts/Install-SkillLinks.ps1)，传入绝对源路径和安装目录。脚本先检查本批次的源目录和名称冲突，再逐个创建目录软链接。指向同一源目录的已有软链接可复用。遇到其他同名条目时保留条目并报告冲突。若目标目录写入或创建软链接需要权限，通过当前环境的授权流程执行。

```powershell
$repoSkills = 'D:\python\config\Agent\skills'
$installer = Join-Path $repoSkills 'skill-link-install\scripts\Install-SkillLinks.ps1'
$requestedSkills = @('skill-one', 'skill-two')
$sources = $requestedSkills | ForEach-Object { Join-Path $repoSkills $_ }
& $installer -SourceDirectories $sources -DestinationRoot 'C:\Path\To\skills'
```

按实际位置替换示例中的路径和技能名。

脚本验证每个条目的类型是 `SymbolicLink`，目标是预期源目录，并通过链接路径读取 `SKILL.md` 核对其内容。汇报安装目录、已创建或复用的链接，以及失败项。软链接创建中途失败时，已成功的链接可以在解决问题后通过重跑复用。通过链接编辑文件会直接修改源目录中的文件。
