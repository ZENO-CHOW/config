---
name: local-project-review-run
description: "Only when explicitly invoked as $local-project-review-run, run this repository's local_review.py on project data identified by absolute or relative paths, including batches selected from a parent directory."
---

# Local project review run

Use this workflow only when the user explicitly invokes `$local-project-review-run`. Similar wording such as “run the local review script” does not activate this skill by itself.

## External API calls

Normal runs of this project use external APIs. An explicit invocation of `$local-project-review-run` authorizes calls to the providers and endpoints already configured for the project's recognition and review stages. This covers the selected projects' drawing inputs and derived review data required by those stages, including calls made by the runner's subprocesses. Run with the existing configuration without separate confirmation for those calls. Changes to API destinations or sending data outside the selected projects require separate authorization.

## Project paths and batch selection

Accept absolute paths and relative paths stated alongside the explicit invocation. Resolve relative paths against the working directory from which the user invoked the task, unless the user specifies another base directory. Do not infer project locations from a repository's `projects/` folder, a prior run, `.env`, or nearby project names.

The user may provide a single project directory, several project directories, or a parent directory for batch selection:

- For a parent directory, run all qualifying project directories directly inside it only when the user asks for all projects.
- If the user names or lists a subset, run only those direct child projects. Resolve subset names/paths against the supplied parent directory.
- Do not recurse into nested directories unless the user explicitly requests recursive discovery.
- If it is unclear whether a supplied directory is itself a project or a parent directory, inspect only enough to determine whether it contains `project_config.json`; if not, treat it as a parent and ask which children to run if the intended selection is still unclear.

Before running, resolve and validate the complete selected project list. Each selected project must exist as a directory and contain `project_config.json` and the expected project inputs. On Linux, the script requires `project_config.json`. If a requested project is missing or invalid, report which one and ask how to proceed rather than silently omitting it.

## Run procedure

1. Locate the repository root containing `local_review.py`. For this app, the current repository is `/home/zeno/python_projects/zhujun/apps/design_instruction_review`.
2. Resolve relative paths using the base above, expand a parent-directory selection into its explicitly requested direct child projects, and validate every selected project before starting any run. A selected project must exist as a directory and contain `project_config.json` and the expected project inputs. On Linux, the script requires `project_config.json`.
3. Use the interpreter the user specified. If they specified `/home/zeno/ENTER/envs/description_review`, run `/home/zeno/ENTER/envs/description_review/bin/python`. Otherwise use that interpreter when it exists; if not, use the project's configured runtime or ask which environment to use if no valid one is available.
4. Run one project at a time, setting `PROJECT_DIR` only for that process. Do not edit `.env`:

   ```sh
   PROJECT_DIR="/absolute/path/to/project" /path/to/python local_review.py
   ```

   Run from the repository root. Preserve the script's output and final JSON. Allow each run to finish unless the user asks to stop. The script writes run outputs and logs into the project directory.
5. If GPU-backed recognition is configured, check whether the execution environment can see the GPU before starting. If the sandbox cannot see a GPU, determine whether the host has one using a read-only check. Run outside the sandbox only through the available approval mechanism; if that is blocked or the host GPU is unavailable, stop and report the specific limitation rather than retrying in a known-incompatible mode.
6. If a user interrupts the run, stop it and its review subprocesses, then report that run as interrupted and identify the partial run directory.

## Report

For each project, report the script exit status, run ID and output directory, recognition/A/B branch statuses, and review coverage counts (`source_items`, `review_items`, `judged_items`, `pending_items`, `failed_items`, `skipped_items`). Call out warning or partial states separately from script success. Link the run directory and relevant project logs when available. Do not claim full review completion when pending or skipped items remain.
