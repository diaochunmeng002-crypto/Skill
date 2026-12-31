# Skills

Personal collection of reusable Codex skills.

## Included skills

- **ca — Code Analyze** — perform one analysis and generate a reading map,
  static call stack, structure diagram, and sequence diagram.
- **cq — Code Quiz** — analyze a real project and generate a small set of
  senior-level, system-thinking questions with source-grounded answers in
  collapsible Markdown blocks.
- **cz — Code Zip** — pack one file or an entire directory into a verified,
  lossless CZ2 archive with readable plaintext output by default.
- **cuz — Code Unzip** — inspect, verify, and restore CZ2 archives without
  silent overwrites or unsafe member paths.
- **cb — Code Breakpoint** — apply breakpoint manifests to a running Visual
  Studio instance.
- **cbp — Code Breakpoint Planner** — turn a debugging goal and analysis
  sources into a breakpoint manifest.
- **cd — Code Debug** — inspect startup entries and add an attach-friendly
  `--debugwait` gate.
- **cdl — Code Debug Launch** — generate a minimal Visual Studio 2022/2026
  Python F5 startup adapter and explain how to set it as the Startup Item.
- **ch — Code How to Run** — generate a concise CLI, service, web, worker, or
  Docker runbook.
- **clg — Code LLM Logging** — capture raw LLM input/output exchanges, render
  readable request Markdown, and integrate the logger into an AI project.
- **ct — Code Translator** — translate readable TXT/Markdown prose into
  Simplified Chinese, writing sibling `_cn` files while preserving code.
- **cbk — Code Backup** — copy files changed from a Git baseline into a
  timestamped sibling backup directory.
- **cs — Code Sync** — preflight and synchronize this Skills repository's local
  skills into Codex or Cursor, with an explicit `-f/--force` one-shot mode.
- **cm — Code Manual** — list personal skills from the Git catalog and mark
  local installation status.

## Structure

```text
Skills/
└── skills/
    └── <skill-name>/
        ├── SKILL.md
        ├── agents/
        ├── scripts/
        ├── references/
        └── assets/
```

Each skill lives in its own lowercase, hyphenated directory under `skills/`.
Only create optional resource directories when the skill actually uses them.

## Adding a skill

1. Create the skill with the `skill-creator` workflow.
2. Keep `SKILL.md` focused on the decisions and constraints that improve the
   requested workflow.
3. Validate the skill with `quick_validate.py`.
4. Commit the complete skill directory together with any required resources.

## Validation

Validate a skill directory before committing:

```powershell
python "$env:CODEX_HOME\skills\.system\skill-creator\scripts\quick_validate.py" `
  "<repo-root>\skills\<skill-name>"
```
