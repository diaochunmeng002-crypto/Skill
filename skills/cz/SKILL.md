---
name: cz
description: Pack a file or directory into a lossless CZ2 text archive, using a human-readable plaintext layout by default and optional compressed blocks with --photo. Use when the user says "cz", "code zip", asks to flatten source files for copying, inspection, or screenshots, or wants to pack a project directory. Always preflight directory contents, show the detailed manifest and scope, and wait for explicit confirmation before writing the directory archive.
metadata:
  short-description: Pack files or directories into readable, verified CZ archives
---

# CZ: Code Zip

Create a lossless `CZ2` text archive. Default output is intentionally
human-readable plaintext; `--photo` is the explicit opt-in to compact encoded
blocks.

## Invocations

Single UTF-8 text file:

```powershell
python scripts/code_zip.py pack path\to\file.py
```

Creates:

```text
path\to\file.py.cz.txt
```

Directory (preflight only):

```powershell
python scripts/code_zip.py pack path\to\project
```

Selected options:

```text
--photo        compact zlib + Crockford Base32 blocks (opt-in)
--include-all  include normally excluded dependency/build/VCS directories
--output PATH  explicit archive path
--force        replace an existing archive only after explicit permission
```

## Single-File Mode

Default `line` layout:

- Requires valid UTF-8 text.
- Preserves UTF-8 BOM as original bytes.
- Escapes backslashes, CR, LF, Tab, other controlled characters, and Unicode
  line separators.
- Original newline sequences restore exactly:
  - CRLF remains CRLF;
  - lone CR remains CR;
  - LF remains LF;
  - trailing newline/no trailing newline is preserved.
- The encoded body is one physical line.
- A literal backslash sequence in the source cannot be mistaken for an escape.
- Original filename, byte length, mode, and SHA-256 are stored in the header.

`--photo` uses `zlib + Crockford Base32` with numbered blocks, per-block CRC32,
and whole-archive SHA-256. It supports any regular file and is safer for
screen reading, screenshots, or photography. Crockford's ambiguous
`0/O` and `1/I/L` characters are normalized during verification.

## Directory Modes

Default `text` layout is readable in a normal editor:

```text
CZ2
<single-line archive metadata; layout="text">
@@CZ-FILE <single-line file metadata; encoding="utf8-lines-v1">
|print("hello")\tLF
|print("world")\tCRLF
@@CZ-END
@@CZ-DIR {"path":"empty","type":"directory"}
END
```

- Every source text line is shown after a `|` prefix.
- The visible suffix (`LF`, `CRLF`, `CR`, or `NONE`) restores the exact
  original line ending and whether the file ended with a newline.
- Backslashes, tabs, control characters, and Unicode line separators are
  escaped so they cannot collide with archive markers.
- A source line beginning with `@@CZ-END` becomes `|@@CZ-END`, so marker text
  cannot close a section early.
- Non-UTF-8 files use `encoding="base64-v1"` in one visible Base64 content
  line, preserving arbitrary bytes without producing opaque numbered blocks.
- Empty files and empty directories remain explicit.

Use `--photo` for a directory only when the user explicitly wants compact
photo/screenshot blocks. That mode stores one embedded ZIP using numbered
Crockford Base32 blocks and per-block CRC32 values.

## Directory Mode: Mandatory Confirmation

For a directory, never add `--apply` on the initial invocation.

First run preflight:

```powershell
python scripts/code_zip.py pack path\to\project
```

The reply must start with `CZ 预检：尚未压缩` and include:

- source directory;
- output `.cz.txt` path;
- archive layout (`text` plaintext or `photo blocks`);
- scope boundary: only current members inside the source directory;
- every included file with relative path and byte size;
- every empty directory;
- default-excluded directories;
- unsupported entries, if any;
- total original size;
- Plan ID.

Wait for the user's explicit confirmation. A request containing a directory is
not confirmation.

After confirmation, rerun with the same options and exact Plan ID:

```powershell
python scripts/code_zip.py pack path\to\project --apply --plan-id <Plan ID>
```

If `--photo` or `--include-all` was used in preflight, repeat it on the apply
command. If the source contents changed, the Plan ID fails and no file is
written.

Default excluded directories:

```text
.git  .venv  venv  __pycache__  .pytest_cache
.mypy_cache  .ruff_cache  node_modules  build  dist
```

Use `--include-all` only when the user explicitly requests those entries, then
repeat the detailed preflight. Symlinks and special files are rejected rather
than followed.

The output archive defaults to the sibling:

```text
<parent>\project.cz.txt
```

It is never written inside the directory being packed.

### Scope Boundary

CZ scans only the selected file or the current members inside the selected
directory. It does not scan the parent directory, user profile, AppData,
temporary directories, or other processes' outputs.

Files created outside the source tree by running a program later, such as
logs, caches, or `last_mini_run_traj.json`-style trajectory files, are not
archive members. State this clearly when reporting execution results and do
not imply that CZ captured them. If the user wants such an external artifact
archived, it must be supplied as its own CZ input.

## Archive Layout

All packages are UTF-8 text:

```text
CZ2
<single-line JSON metadata>
<line payload, readable text sections, or numbered Crockford32 blocks>
END
```

File metadata records:

- original basename;
- layout and encoding;
- original byte count and SHA-256;
- file mode;
- compression/encoding and block metadata for `--photo`.

Directory metadata records:

- archive basename;
- layout (`text` by default, `blocks` for `--photo`);
- for `text`, a section per member with relative POSIX path, type, encoding,
  byte count, mode, and SHA-256;
- for `blocks`, embedded ZIP size/SHA-256 and block count/per-block CRC;
- empty directories and non-UTF-8 files are explicit.

## Safety

- Never modify the input file or directory.
- Never write an archive inside its source directory.
- Do not overwrite an existing `.cz.txt` unless the user explicitly asks and
  `--force` is supplied.
- Do not double-pack an input ending in `.cz.txt`.
- Single-file line mode rejects non-UTF-8 bytes; use `--photo` for byte-safe
  compression.
- Directory output is one archive regardless of member count.
- Do not silently exclude a directory not listed above.
