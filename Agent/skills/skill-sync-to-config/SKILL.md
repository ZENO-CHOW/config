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
5. Before replacing the local skill path, confirm it is the selected entry in the intended user skills directory and inspect its contents. If it is already a symbolic link to the verified repository destination, verify the target and finish without replacing it. Otherwise, replace only that skill directory with a directory symbolic link to the verified repository destination. Do not remove a directory containing files that were not synchronized or confirmed for removal. If link creation fails, preserve the local copy and report the error.
6. Verify that the local path is a directory symbolic link, its resolved target is the expected repository skill directory, and opening the local `SKILL.md` resolves to the repository content.
7. Commit only when the user explicitly asks for a commit in the current request. Before committing, read the repository commit-message skill, independently review the proposed message as it requires, stage only the synchronized skill files, and follow the repository's commit rules. Never add a co-author header unless the user explicitly requests a real human co-author.

## Explicit-only invocation

The paired `agents/openai.yaml` sets `policy.allow_implicit_invocation: false`. Preserve this setting when updating the skill. This keeps the workflow out of automatic skill selection while allowing the user to invoke it directly.
