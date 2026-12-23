---
name: skill-sync-to-config
description: Synchronize a selected local Codex skill into the config repository, validate it, and link the local skill path to the repository copy. Requires explicit user invocation and either the config repository root as the working directory or a local path supplied by the user.
---

# Sync a Local Skill to Config

Use this workflow only when the user explicitly calls `$skill-sync-to-config` or names this skill and asks to use it. Mentions, requests to install or edit this skill, and handoffs from other skills do not count as invocation.

## Paths

- Use the local config repository root supplied by the user. If the user supplies no path, use the current working directory only when it is the config repository root.
- Resolve the candidate directory and verify that `git rev-parse --show-toplevel` run there returns that same directory. Confirm it is the config repository using its Git metadata or its `Agent/skills` layout. If the root cannot be verified, ask the user for the local config repository root before making changes. Run repository commands from the verified root.
- The repository destination is `Agent/skills/<skill-name>` under the verified root. Resolve the local source from the user's path or skill home if supplied. Otherwise, use `skills/<skill-name>` under `CODEX_HOME`, or `.codex/skills/<skill-name>` under the user's home directory when `CODEX_HOME` is unset. Verify ownership before changing a user-specified source path or skill home.

## Procedure

1. Read repository `AGENTS.md` files and the applicable skill or commit instructions. Check `git status` before editing. Never include unrelated worktree changes in the skill commit.
2. Identify the exact source skill directory and validate its `SKILL.md` name matches the directory name. Inspect all files in the source; synchronize the complete skill folder, including `agents/`, `references/`, `scripts/`, and assets when present.
3. Inspect the destination. If it contains a different skill name or untracked content that is not part of this sync, stop before overwriting it. Copy only the selected skill into `Agent/skills/<skill-name>`; do not copy personal configuration, secrets, caches, or unrelated local files.
4. Validate the repository copy. Use the available Skill Creator validator when installed, check YAML/frontmatter and referenced paths, and compare source/destination file lists and hashes. If the skill has scripts, run only the checks its own instructions require.
5. Before replacing the local skill path, confirm it is the selected entry in the intended user skills directory and inspect its contents. If it is already a symbolic link to the verified repository destination, keep it and continue through verification and registration. Otherwise, replace only that skill directory with a directory symbolic link to the verified repository destination. Do not remove a directory containing files that were not synchronized or confirmed for removal. If link creation fails, preserve the local copy and report the error.
6. Verify that the local path is a directory symbolic link, its resolved target is the expected repository skill directory, and opening the local `SKILL.md` resolves to the repository content.
7. Immediately run the local registration step below for each verified installation, including updates through an existing link. Skip repository-only copies, unverified paths, conflicts and failed items.
8. Commit only when the user explicitly asks for a commit in the current request. Before committing, read the repository commit-message skill, independently review the proposed message as it requires, stage only the synchronized skill files, and follow the repository's commit rules. Never add a co-author header unless the user explicitly requests a real human co-author.

## Local registration

From the verified config root use the shared [registrar](../skill-link-install/scripts/register-link.py) directly (Python 3.9+ standard library). This does not invoke the installer. Pass the absolute repository directory first and the original, unresolved local link path second.

```bash
python3 -I Agent/skills/skill-link-install/scripts/register-link.py "$repo_skill" "$local_skill"
```

```powershell
py -3 -I Agent/skills/skill-link-install/scripts/register-link.py $repoSkill $localSkill
if ($LASTEXITCODE -ne 0) { throw 'Check local registration' }
```

The helper verifies the link again and updates the device’s v2 `installations` array by agent, skill, scope and (for repo only) repoRoot. It records method `symlink` and updates the `agents` summary without replacing other locations. The scope comes from the original installation directory. Use the consuming Git repository’s absolute root for repoRoot, never the resolved config source. Unverified locations and existing v1 installations retain scope `unknown`. It recognizes the Codex directory above, `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills` and `${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills`. The corresponding Git root directories are `.codex/skills`, `.claude/skills` and `.opencode/skills`. For a confirmed agent using `.agents/skills` under the home directory or Git root, or for a confirmed custom root, insert `--agent codex` before the paths or use the verified ID (`claude-code`, `deepseek-harness`, `opencode`, `agy`). Report destinations of uncertain ownership as unregistered. Never guess an agent.

Use the target user's `~/.local/state/skills-panel/skills.local.json` (Windows `%LOCALAPPDATA%\skills-panel\skills.local.json`) or set `SKILLS_PANEL_FILE` to an absolute local JSON path outside repositories, skills and synced folders. Check this location yourself because sync folders cannot all be detected. Set `SKILLS_PANEL_DEVICE` to the current panel alias if different from the hostname (30 UTF-16 units maximum). A missing file is initialized and a blank alias is bound to the device. Never stage this file. Report registration separately from sync, including the path or reason for skipping. If the helper is missing, the device differs, validation fails or writing fails, preserve the link and existing data, resolve the cause and retry only registration. Run `python3 Agent/skills-panel/serve.py` from config with the same environment and click “刷新登记”, or reimport the latest file into the offline panel.

## Explicit-only invocation

The paired `agents/openai.yaml` sets `policy.allow_implicit_invocation: false`. Preserve this setting when updating the skill. This keeps the workflow out of automatic skill selection while allowing the user to invoke it directly.
