---
name: cz
description: Pack a file into a lossless CZ2 text archive, or pack a directory into one compressed, checksummed CZ2 text archive. Use when the user says "cz", "code zip", asks to flatten a source file for copying or screenshots, or wants to pack a project directory. Always preflight directory contents, show the detailed manifest, and wait for explicit confirmation before writing the directory archive.
metadata:
  short-description: Pack files or directories into verified CZ text archives
---

# CZ: Code Zip

Create a lossless `CZ2` text archive. CZ is a reversible textual
representation, not integrity-destroying compression.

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
--photo        compressed zlib + Crockford Base32 blocks for screenshots/photos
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

## Directory Mode: Mandatory Confirmation

For a directory, never add `--apply` on the initial invocation.

First run preflight:

```powershell
python scripts/code_zip.py pack path\to\project
```

The reply must start with `CZ 预检：尚未压缩` and include:

- source directory;
- output `.cz.txt` path;
- every included file with relative path and byte size;
- every empty directory;
- default-excluded directories;
- unsupported entries, if any;
- total original size;
- Plan ID.

Wait for the user's explicit confirmation. A request containing a directory is
not confirmation.

After confirmation, rerun with the exact Plan ID:

```powershell
python scripts/code_zip.py pack path\to\project --apply --plan-id <Plan ID>
```

If the source contents changed, the Plan ID fails and no file is written.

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

## Archive Layout

All packages are UTF-8 text:

```text
CZ2
<single-line JSON metadata>
<line payload or numbered Crockford32 blocks>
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
- every member's relative POSIX path and type;
- file sizes, modes, and SHA-256 values;
- empty directories;
- compressed archive size and SHA-256;
- block count and per-block CRC in the body.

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
