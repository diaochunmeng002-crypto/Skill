---
name: cbk
description: Back up files changed from a Git baseline into a timestamped directory beside the repository. Use when the user says "cbk", "code backup", "代码备份", or asks for a file-tree safety backup of modified tracked and untracked files. Do not commit, push, or replace the repository with a summary-only backup.
metadata:
  short-description: Back up changed files beside the repository
---

# CBK: Code Backup

Create a file-tree safety backup of the working changes relative to a selected
Git baseline.

## Default Layout

```text
<repo-parent>/
|-- <repo>/
`-- backup-<repo>-vs-<base>-yyyyMMdd-HHmmss/
    |-- MANIFEST.txt
    `-- <changed files with repository-relative paths>
```

The backup directory is a sibling of the repository, not a directory inside the
repository and not a summary file in the repository root.

## Workflow

1. Resolve the target repository:
   - use an explicit `-RepoRoot` when provided;
   - otherwise use the current Git worktree root.
2. Resolve the comparison baseline:
   - use an explicit `-BaseRef` when provided;
   - otherwise check `origin/HEAD`, `origin/main`, `origin/master`, `main`, then
     `master`.
3. Run the bundled script with an absolute path:

   ```powershell
   & "<skill-dir>\scripts\backup-changed.ps1" `
     -RepoRoot "C:\src\project" `
     -BaseRef "origin/main"
   ```

4. Report the returned backup directory, copied count, base ref, and manifest
   path. Do not claim success when the script reports zero copied files.

## Backup Scope

Include:

- tracked files that differ from the base, including staged and unstaged edits;
- untracked files not ignored by Git;
- test source files by default.

Exclude by default:

- `bin/`
- `obj/`
- `.vs/`

Use `-IncludeBuildArtifacts` to override those exclusions.
Use `-ExcludeTests` only when the user explicitly requests it.

Deleted files cannot be copied. List them in `MANIFEST.txt`.

## Options

```powershell
# Back up to an explicit parent directory.
& "<skill-dir>\scripts\backup-changed.ps1" `
  -RepoRoot "C:\src\project" `
  -BackupParent "D:\backups"

# Use an exact output directory.
& "<skill-dir>\scripts\backup-changed.ps1" `
  -RepoRoot "C:\src\project" `
  -OutputDirectory "D:\backups\project-20261130"

# Inspect the planned file set without copying.
& "<skill-dir>\scripts\backup-changed.ps1" `
  -RepoRoot "C:\src\project" `
  -BaseRef "origin/main" `
  -DryRun
```

## Safety Rules

- Do not run `git add`, `git commit`, or `git push`.
- Do not modify or clean the source repository.
- Do not overwrite an existing backup directory.
- If there are no changed files, do not create an empty backup directory.
- Preserve repository-relative paths and use `-LiteralPath` when copying.
- Keep the full file contents; do not replace them with a diff or narrative
  summary.

## Relation to Other Skills

- `cm` lists this skill as a backup tool.
- `ca` and `ce` analyze code but do not create backups.
- `ch` documents how to run a project.
- `cbk` only creates the backup snapshot and manifest.
