---
name: skill-link-install
description: 用户显式调用时，将已有的 Codex 技能通过目录软链接安装到指定的 Windows 目录，支持单个技能和批量安装。
---

# 用软链接安装 Codex 技能

仅在用户主动调用 `$skill-link-install` 时使用。提及、编辑或安装本技能不算调用。保留 `agents/openai.yaml` 中的 `allow_implicit_invocation: false`。

1. 根据请求确定每个技能的源目录和安装目录。仓库已有技能通常位于 `D:\python\config\Agent\skills`；当前仓库中则位于 `Agent/skills`。用户指定目录时直接使用。用户只要求用户级安装时，使用 `CODEX_HOME` 下的 `skills`，未设置时使用 `$HOME/.codex/skills`。
2. 使用包含 `SKILL.md` 的技能源目录。若主技能通过 `../<技能名>/SKILL.md` 引用同级子技能，并且用户要求安装这套技能，把这些子技能一并传给脚本。将整个技能目录作为链接目标，使 `agents/`、`references/` 和 `scripts/` 随源文件一起可用。若任务还涉及把本地技能内容迁入仓库，仅在用户也主动调用 `$skill-sync-to-config` 时使用该技能。
3. 按当前操作系统选择脚本：Windows 使用 [Install-SkillLinks.ps1](scripts/Install-SkillLinks.ps1)，Linux 使用 [install-skill-links.sh](scripts/install-skill-links.sh)。macOS 可使用 Bash 脚本（需要 Bash 4.4+ 和支持 `realpath -m/-e` 的工具），否则用对应系统的原生方式实现相同检查并逐项调用下方登记脚本。传入绝对源路径和安装目录。脚本先检查本批次的源目录和名称冲突，再逐个创建目录软链接。指向同一源目录的已有软链接可复用；遇到其他同名条目时保留条目并报告冲突。若目标目录写入或创建软链接需要权限，通过当前环境的授权流程执行。
4. 先按下节确认本机文件、设备和智能体。登记需要 Python 3.9+ 标准库。以目标用户身份运行，避免提权后误用另一用户的默认路径。

```powershell
$repoSkills = 'D:\python\config\Agent\skills'
$installer = Join-Path $repoSkills 'skill-link-install\scripts\Install-SkillLinks.ps1'
$requestedSkills = @('skill-one', 'skill-two')
$sources = $requestedSkills | ForEach-Object { Join-Path $repoSkills $_ }
& $installer -SourceDirectories $sources -DestinationRoot 'C:\Path\To\skills' -Agent codex
```

Linux 示例：

```bash
repo_skills='/path/to/config/Agent/skills'
requested_skills=(skill-one skill-two)
sources=()
for skill in "${requested_skills[@]}"; do
  sources+=("$repo_skills/$skill")
done
destination_root="${CODEX_HOME:-$HOME/.codex}/skills"
"$repo_skills/skill-link-install/scripts/install-skill-links.sh" \
  "$destination_root" "${sources[@]}"
```

按实际位置替换示例中的路径和技能名。

脚本验证每个条目都是目录软链接，目标是预期源目录，并通过链接路径读取 `SKILL.md` 核对其内容。汇报安装目录、已创建或复用的链接，以及失败项。软链接创建中途失败时，已成功的链接可以在解决问题后通过重跑复用。通过链接编辑文件会直接修改源目录中的文件。

## 自动更新本机登记

- 默认文件为 Linux/macOS 的 `~/.local/state/skills-panel/skills.local.json` 或 Windows 的 `%LOCALAPPDATA%\skills-panel\skills.local.json`。用 `SKILLS_PANEL_FILE` 指定绝对 JSON 文件路径。已有面板导出文件时指向本机那一份。确保文件在仓库、技能目录及所有同步目录之外，脚本只能识别部分同步目录。不要提交或同步登记文件。
- 设备默认用主机名。用 `SKILLS_PANEL_DEVICE` 指定当前设备的面板别名（最多 30 个 UTF-16 单元）。例如 Bash 在命令前加 `SKILLS_PANEL_DEVICE=工作机 SKILLS_PANEL_FILE="$HOME/.local/state/skills-panel/skills.local.json"`，PowerShell 在当前进程设置 `$env:SKILLS_PANEL_DEVICE = '工作机'` 和 `$env:SKILLS_PANEL_FILE = "$env:LOCALAPPDATA\skills-panel\skills.local.json"`。缺失时初始化版本 2，空设备名绑定当前设备。非空别名不符时核实文件归属，禁止强改别名绕过检查。
- 自动识别上述 Codex 用户目录、`${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills` 和 `${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills`。目标 Git 仓库根下的 `.codex/skills`、`.claude/skills` 和 `.opencode/skills` 分别识别为对应智能体的仓库级目录。共享的 `.agents/skills`（用户主目录下或目标 Git 仓库根下）及其他目录仅在明确归属时指定 Bash 首参数 `--agent ID` 或 PowerShell `-Agent ID`。ID 限 `codex`、`claude-code`、`deepseek-harness`、`opencode`、`agy`。未知目标跳过登记并提示，共享目录或归属冲突先核实，禁止猜测或批量推断多个智能体。
- 每个新建或复用的链接验证后立即调用 [register-link.py](scripts/register-link.py)，在本机 JSON v2 的 `installations` 中按 `agent`、`skill`、`scope` 和仓库级的 `repoRoot` 增量登记 `method: symlink`，并更新 `agents` 摘要。用户级为 `user`，仓库级为 `repo`，只记录安装位置所属目标仓库的绝对根目录。禁止按链接源判断仓库。其他自定义目录与 v1 的已有安装保留为 `unknown`（范围待核对），不得猜测路径。不预登记，不登记失败、冲突、仅入库或普通目录。后续失败不撤销已成功项。登记异常会报告并以非零状态结束，已验证链接保留。分别汇报安装和登记结果及文件位置，禁止以空模板覆盖异常文件。检查权限、JSON、设备及并发操作后可重跑，或仅执行 `python3 -I /绝对路径/register-link.py --agent codex "$source" "$target"`（Windows 可用 `py -3 -I`）。参数依次是源目录和未解引用的本地链接路径。若发现遗留的同名 `.lock`，先确认没有写入者。从 config 根运行 `python3 Agent/skills-panel/serve.py`，使用与登记相同的环境，点击“刷新登记”。离线面板需重新导入最新文件，避免用旧页面导出覆盖新记录。
