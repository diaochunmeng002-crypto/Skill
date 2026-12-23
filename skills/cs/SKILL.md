---
name: cs
description: Preflight and synchronize skills from the current Skills repository into a target agent such as Codex or Cursor. Use when the user says "cs", "code sync", asks to install or update this repository's local skills in an agent, or wants a batch sync plan. Require this Skills repository, use only the local checkout without network refresh, make ordinary cs invocations read-only, and allow -f/--force only when the user explicitly requests one-shot synchronization.
metadata:
  short-description: Sync this Skills repo into an agent
---

# CS: Code Sync

Copy skills from this Skills repository into the discovery directory of a target
agent.

## Hard Boundaries

CS is valid only inside the Skills repository:

```text
origin: diaochunmeng002-crypto/Skill
layout: AGENTS.md + skills/<name>/SKILL.md
```

If the current repository does not match, report the validation error and stop.
Do not search for another skills project and do not operate on arbitrary
repositories.

CS never runs:

- `git pull`
- `git fetch`
- network downloads
- skill marketplace installation

The user updates the repository manually. CS synchronizes the current local
checkout only.

## Supported Agents

### Cursor

```text
user scope:    ~/.cursor/skills/
project scope: <repo>/.cursor/skills/
```

### Codex

```text
user scope:
  $CODEX_HOME/skills/
  fallback: ~/.codex/skills/
  fallback: ~/.agents/skills/

project scope: <repo>/.agents/skills/
```

If the current agent cannot be detected, ask once whether the target is Cursor
or Codex before running preflight.

## Workflow

The script is:

```text
scripts/sync-skills.py
```

### 1. Preflight only — do not sync yet

Show the plan without modifying files:

```powershell
python scripts/sync-skills.py --agent cursor --scope user
```

Never add `--apply` to the initial `cs` invocation. Invoking `cs` is a request
for this preflight, not confirmation to write files.

Select individual skills with repeated `--skill`:

```powershell
python scripts/sync-skills.py `
  --agent cursor `
  --scope user `
  --skill ca `
  --skill ct
```

Preflight:

- verifies the repository identity and layout;
- lists install, update, and already-identical skills;
- reports source file changes and target-only files for updates;
- reports installed skills absent from the repository without deleting them;
- returns a deterministic `Plan ID`;
- writes nothing.

### 2. One confirmation

The reply after preflight must start with `CS 预检：尚未同步`. Do not describe
skills as installed or updated until `--apply` succeeds.

Present the complete plan to the user once:

- target agent, scope, and target directory;
- selected skill count;
- install/update/same lists;
- update details;
- Plan ID.

Do not ask once per skill. The user's explicit confirmation covers the complete
plan.

Do not treat the initial `cs` invocation as that confirmation. Wait for the
user's reply after seeing the plan.

### 3. Apply

After confirmation, run:

```powershell
python scripts/sync-skills.py `
  --agent cursor `
  --scope user `
  --apply `
  --plan-id <preflight-plan-id>
```

Pass the same `--skill` options used during preflight.

The script:

- recomputes the complete plan;
- refuses to write if the Plan ID has changed;
- stages each skill beside the target;
- restores inherited permissions on Windows staging directories;
- verifies staged content;
- atomically replaces changed skill directories;
- preserves unrelated target skills;
- reports installed, updated, and unchanged counts.

### One-shot force mode

Only when the user explicitly writes `cs -f` or `cs --force`, treat that
invocation itself as confirmation to synchronize immediately:

```powershell
python scripts/sync-skills.py --agent codex --scope user --force
```

The script still prints the complete plan and orphan-skill warnings, then
applies it in the same process using the freshly computed Plan ID. It never
deletes entire orphan skills. Do not infer `-f/--force` from ordinary wording
such as "go", "ok", or "确认"; ordinary `cs` remains preflight-only until the
user confirms the displayed plan.

## Update Semantics

- Missing target directory: install the full source skill tree.
- Existing target directory equals source: no-op.
- Existing target directory differs: synchronize to the exact source tree.
- Target-only files are removed during an update; preflight shows their count.
- Entire target skills absent from the repository are reported as warnings and
  are never removed automatically.
- `__pycache__`, `.pyc`, `.pyo`, `.DS_Store`, and `Thumbs.db` are ignored.
- The source skill directory is never modified.

## Required Response on Invalid Use

If CS is invoked outside the Skills repository, relay the script error:

```text
错误：CS 只能用于 diaochunmeng002-crypto/Skill 这个 Skills 项目。
```

Do not attempt to run it elsewhere.

If the user asks CS to pull the latest version, explain that CS does not use
network refresh and ask them to pull manually; only run preflight after the
local repository has been updated.

## Scope Rules

- Do not sync hidden source directories such as `skills/.system`.
- Do not touch target skills that are not selected in the current plan.
- Do not auto-commit or push either repository.
- Do not bypass a changed Plan ID.
- Do not use `--force` unless the user explicitly included `-f` or `--force`.
- Do not create symlinks; copy files by default.
- Prefer `user` scope unless the user explicitly requests project-local
  installation.
