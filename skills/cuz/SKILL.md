---
name: cuz
description: Inspect, verify, and restore CZ2 text archives into the original file or directory. Use when the user says "cuz", "code unzip", or asks to decode a .cz.txt package. Always show a read-only preflight with archive type, original name, members, target path, and conflicts; restore only after explicit confirmation with the Plan ID.
metadata:
  short-description: Verify and restore CZ files or directories
---

# CUZ: Code Unzip

Verify and restore a `CZ2` text archive produced by CZ.

## Mandatory Two-Phase Workflow

First run only preflight:

```powershell
python scripts/code_zip.py unpack path\to\file.py.cz.txt
python scripts/code_zip.py unpack path\to\project.cz.txt
```

The reply must start with `CUZ 预检：尚未还原` and include:

- archive path and type (`file` or `directory`);
- original name;
- restore target;
- for a directory, every member path, type, byte size, and mode;
- output conflict state;
- Plan ID.

Do not write or overwrite anything before the user confirms.

After confirmation, run with the exact Plan ID:

```powershell
python scripts/code_zip.py unpack path\to\archive.cz.txt `
  --apply --plan-id <Plan ID>
```

## Supported Modes

- `line`: unescape a single-file UTF-8 line representation.
- `blocks`: validate numbered Crockford Base32 blocks, CRC32, decompress, and
  restore a file.
- directory package: validate every ZIP member against the JSON manifest and
  restore a complete directory tree.

Optional arguments:

```text
--output PATH  explicit restore target
--force        replace an existing target only after explicit permission
```

## Verification

Before writing:

1. Check the `CZ2` envelope and version.
2. Verify block count, order, and per-block CRC32.
3. Verify compressed archive byte count and SHA-256.
4. For files, verify restored byte count and original SHA-256.
5. For directories, verify the ZIP member set and every member's byte count and
   SHA-256 against the manifest.
6. Recompute the Plan ID so changed archives or targets are rejected.

## Directory Restore

- Validate every member as a safe relative POSIX path.
- Reject absolute paths, `..`, backslashes, duplicates, and paths outside the
  target.
- Restore into a temporary sibling directory.
- Verify every member before moving the completed tree into place.
- Do not merge into or overwrite an existing directory without explicit user
  authorization and `--force`.
- Existing target skills/files are never silently replaced.

## Output and Conflict Rules

Default output is in the archive's directory:

```text
file.py.cz.txt    -> file.py
project.cz.txt    -> project\
```

- Never modify the archive.
- Do not overwrite an existing file or directory unless the user explicitly
  authorizes replacement and `--force` is supplied.
- On any CRC, size, SHA-256, ZIP, or path-safety failure, leave no partial
  output.
- Report the final restored path and member count.
- A valid CZ package must round-trip to the same raw bytes, allowing Git content
  comparison to remain clean when the original path and mode are restored.
