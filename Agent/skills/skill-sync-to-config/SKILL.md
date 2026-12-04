---
name: skill-sync-to-config
description: Synchronize an explicitly selected local Codex skill into D:\python\config\Agent\skills, validate it, and link the local skill path to the repository copy. Use only when the user explicitly invokes this skill or directly requests this sync-and-link operation.
---

# Sync a Local Skill to Config

Use this workflow only after explicit invocation, such as `$skill-sync-to-config`, or a direct user request to sync a named local skill into the config repository and link it. Do not invoke it implicitly for ordinary skill edits, file copies, or requests that merely mention the config repository.

## Paths

- Config repository: `D:\python\config`
- Repository skills: `D:\python\config\Agent\skills\<skill-name>`
- Default local skills: `C:\Users\EDY\.codex\skills\<skill-name>`
- If the user names a different source path or skill home, use that path and verify its ownership before changing it.

## Procedure

1. Read repository `AGENTS.md` files and the applicable skill or commit instructions. Check `git status` before editing. Never include unrelated worktree changes in the skill commit.
2. Identify the exact source skill directory and validate its `SKILL.md` name matches the directory name. Inspect all files in the source; synchronize the complete skill folder, including `agents/`, `references/`, `scripts/`, and assets when present.
3. Inspect the destination. If it contains a different skill name or untracked content that is not part of this sync, stop before overwriting it. Copy only the selected skill into `Agent/skills/<skill-name>`; do not copy personal configuration, secrets, caches, or unrelated local files.
4. Validate the repository copy. Use the available Skill Creator validator when installed, check YAML/frontmatter and referenced paths, and compare source/destination file lists and hashes. If the skill has scripts, run only the checks its own instructions require.
5. Before replacing the local skill path, confirm it resolves to the intended user skills directory and inspect its contents. If it is already a symbolic link to the repository destination, verify the target and finish without replacing it. Otherwise, replace only that skill directory with a directory symbolic link to `D:\python\config\Agent\skills\<skill-name>`. Do not remove a directory containing files that were not synchronized or confirmed for removal. If link creation fails, preserve the local copy and report the error.
6. Verify `LinkType` is `SymbolicLink`, the link target is the expected repository skill directory, and opening the local `SKILL.md` resolves to the repository content.
7. Commit only when the user explicitly asks for a commit in the current request. Before committing, read the repository commit-message skill, independently review the proposed message as it requires, stage only the synchronized skill files, and follow the repository's commit rules. Never add a co-author header unless the user explicitly requests a real human co-author.

## Explicit-only invocation

The paired `agents/openai.yaml` sets `policy.allow_implicit_invocation: false`. Preserve this setting when updating the skill. This keeps the workflow out of automatic skill selection while allowing the user to invoke it directly.
