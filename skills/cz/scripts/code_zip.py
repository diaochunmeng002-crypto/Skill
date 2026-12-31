#!/usr/bin/env python3
"""Pack and restore lossless CZ2 text archives."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import uuid
import zipfile
import zlib
from pathlib import Path, PurePosixPath


FORMAT_VERSION = "CZ2"
DEFAULT_BLOCK_SIZE = 100
DEFAULT_EXCLUDED_DIRECTORIES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CROCKFORD_DECODE = {char: index for index, char in enumerate(CROCKFORD_ALPHABET)}
BLOCK_PATTERN = re.compile(
    r"^\[(?P<index>\d+)/(?P<total>\d+)\]\s+"
    r"(?P<payload>[0-9A-Za-z\s-]+?)\s+CRC=(?P<crc>[0-9A-Fa-f]{8})$"
)
ESCAPE_DECODE = {
    "\\": "\\",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
TEXT_FILE_ENCODING = "utf8-lines-v1"
BINARY_FILE_ENCODING = "base64-v1"
LINE_ENDINGS = {
    "CRLF": "\r\n",
    "LF": "\n",
    "CR": "\r",
    "NONE": "",
}
FILE_MARKER = "@@CZ-FILE "
DIRECTORY_MARKER = "@@CZ-DIR "
END_MARKER = "@@CZ-END"

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def plan_id(payload: object) -> str:
    return sha256_bytes(canonical_json(payload).encode("utf-8"))


def escape_text(text: str) -> str:
    result: list[str] = []
    for char in text:
        code = ord(char)
        if char == "\\":
            result.append("\\\\")
        elif char == "\n":
            result.append("\\n")
        elif char == "\r":
            result.append("\\r")
        elif char == "\t":
            result.append("\\t")
        elif code < 0x20 or code == 0x7F:
            result.append(f"\\x{code:02x}")
        elif char in {"\u0085", "\u2028", "\u2029"}:
            result.append(f"\\u{code:04x}")
        else:
            result.append(char)
    return "".join(result)


def unescape_text(text: str) -> str:
    result: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char != "\\":
            result.append(char)
            index += 1
            continue
        if index + 1 >= len(text):
            raise RuntimeError("truncated escape sequence")
        code = text[index + 1]
        if code in ESCAPE_DECODE:
            result.append(ESCAPE_DECODE[code])
            index += 2
            continue
        if code in {"x", "u"}:
            digits = 2 if code == "x" else 4
            start = index + 2
            value = text[start : start + digits]
            if len(value) != digits or not re.fullmatch(r"[0-9A-Fa-f]+", value):
                raise RuntimeError(f"invalid \\{code} escape")
            result.append(chr(int(value, 16)))
            index = start + digits
            continue
        raise RuntimeError(f"unknown escape sequence \\{code}")
    return "".join(result)


def split_text_lines(text: str) -> list[tuple[str, str]]:
    lines: list[tuple[str, str]] = []
    start = 0
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\r":
            if index + 1 < len(text) and text[index + 1] == "\n":
                lines.append((text[start:index], "CRLF"))
                index += 2
            else:
                lines.append((text[start:index], "CR"))
                index += 1
            start = index
            continue
        if char == "\n":
            lines.append((text[start:index], "LF"))
            index += 1
            start = index
            continue
        index += 1
    if start < len(text):
        lines.append((text[start:], "NONE"))
    return lines


def crockford_encode(data: bytes) -> str:
    buffer = 0
    bits = 0
    result: list[str] = []
    for byte in data:
        buffer = (buffer << 8) | byte
        bits += 8
        while bits >= 5:
            bits -= 5
            result.append(CROCKFORD_ALPHABET[(buffer >> bits) & 31])
            buffer &= (1 << bits) - 1
    if bits:
        result.append(CROCKFORD_ALPHABET[(buffer << (5 - bits)) & 31])
    return "".join(result)


def canonical_crockford(text: str) -> str:
    result: list[str] = []
    for char in text:
        if char.isspace() or char == "-":
            continue
        normalized = char.upper()
        if normalized == "O":
            normalized = "0"
        elif normalized in {"I", "L"}:
            normalized = "1"
        result.append(normalized)
    return "".join(result)


def crockford_decode(text: str) -> bytes:
    cleaned = canonical_crockford(text)
    buffer = 0
    bits = 0
    result = bytearray()
    for char in cleaned:
        if char not in CROCKFORD_DECODE:
            raise RuntimeError(f"invalid Crockford32 character: {char!r}")
        buffer = (buffer << 5) | CROCKFORD_DECODE[char]
        bits += 5
        while bits >= 8:
            bits -= 8
            result.append((buffer >> bits) & 0xFF)
            buffer &= (1 << bits) - 1
    if bits and buffer != 0:
        raise RuntimeError("non-zero Crockford32 padding bits")
    return bytes(result)


def encode_blocks(encoded: str, block_size: int) -> list[str]:
    chunks = [
        encoded[index : index + block_size]
        for index in range(0, len(encoded), block_size)
    ]
    total = len(chunks)
    lines = []
    for index, chunk in enumerate(chunks, start=1):
        crc = zlib.crc32(chunk.encode("ascii")) & 0xFFFFFFFF
        grouped = " ".join(
            chunk[offset : offset + 5]
            for offset in range(0, len(chunk), 5)
        )
        lines.append(f"[{index:04d}/{total:04d}] {grouped}  CRC={crc:08X}")
    return lines


def decode_blocks(lines: list[str], expected_count: int) -> str:
    if len(lines) != expected_count:
        raise RuntimeError(
            f"expected {expected_count} payload blocks, found {len(lines)}"
        )
    chunks: list[str] = []
    for expected_index, line in enumerate(lines, start=1):
        match = BLOCK_PATTERN.fullmatch(line)
        if not match:
            raise RuntimeError(f"invalid payload block {expected_index}")
        index = int(match.group("index"))
        total = int(match.group("total"))
        if index != expected_index or total != expected_count:
            raise RuntimeError(
                f"block index mismatch at {expected_index}: got {index}/{total}"
            )
        chunk = canonical_crockford(match.group("payload"))
        actual_crc = zlib.crc32(chunk.encode("ascii")) & 0xFFFFFFFF
        expected_crc = int(match.group("crc"), 16)
        if actual_crc != expected_crc:
            raise RuntimeError(f"CRC mismatch in payload block {expected_index}")
        chunks.append(chunk)
    return "".join(chunks)


def file_mode(path: Path) -> str:
    executable = path.stat().st_mode & stat.S_IXUSR
    return "100755" if executable else "100644"


def restore_mode(path: Path, mode: str) -> None:
    if os.name != "nt":
        try:
            os.chmod(path, int(mode, 8) & 0o777)
        except (OSError, ValueError):
            pass


def path_lexists(path: Path) -> bool:
    return os.path.lexists(path)


def describe_target(path: Path) -> dict:
    if not path_lexists(path):
        return {"exists": False}
    if path.is_symlink():
        return {
            "exists": True,
            "type": "symlink",
            "target": os.readlink(path),
        }
    if path.is_file():
        content = path.read_bytes()
        return {
            "exists": True,
            "type": "file",
            "bytes": len(content),
            "mode": file_mode(path),
            "sha256": sha256_bytes(content),
        }
    if path.is_dir():
        entries: list[dict] = []
        for current, directories, filenames in os.walk(
            path, topdown=True, followlinks=False
        ):
            current_path = Path(current)
            for directory in sorted(directories):
                item = current_path / directory
                relative = item.relative_to(path).as_posix()
                if item.is_symlink():
                    entries.append(
                        {
                            "path": relative,
                            "type": "symlink",
                            "target": os.readlink(item),
                        }
                    )
                else:
                    entries.append({"path": relative, "type": "directory"})
            for filename in sorted(filenames):
                item = current_path / filename
                relative = item.relative_to(path).as_posix()
                if item.is_symlink():
                    entries.append(
                        {
                            "path": relative,
                            "type": "symlink",
                            "target": os.readlink(item),
                        }
                    )
                elif item.is_file():
                    content = item.read_bytes()
                    entries.append(
                        {
                            "path": relative,
                            "type": "file",
                            "bytes": len(content),
                            "mode": file_mode(item),
                            "sha256": sha256_bytes(content),
                        }
                    )
                else:
                    entries.append({"path": relative, "type": "other"})
        entries.sort(key=lambda item: item["path"])
        return {"exists": True, "type": "directory", "entries": entries}
    return {"exists": True, "type": "other"}


def ensure_target_unchanged(output: Path, expected: dict) -> None:
    if describe_target(output) != expected:
        raise RuntimeError(
            "restore target changed after preflight; rerun preflight before restoring"
        )


def remove_path(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        path.unlink()
    else:
        shutil.rmtree(path)


def replace_with_staged(staged: Path, output: Path) -> None:
    backup: Path | None = None
    if path_lexists(output):
        backup = output.parent / f".{output.name}.cuz-backup-{uuid.uuid4().hex}"
        output.replace(backup)
    try:
        staged.replace(output)
    except Exception:
        if backup is not None and path_lexists(backup) and not path_lexists(output):
            backup.replace(output)
        raise
    if backup is not None:
        remove_path(backup)


def validate_member_name(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or ":" in value
    ):
        raise RuntimeError(f"invalid archive member path: {value!r}")
    member = PurePosixPath(value)
    if member.is_absolute() or ".." in member.parts or "." in member.parts:
        raise RuntimeError(f"unsafe archive member path: {value!r}")
    normalized = member.as_posix()
    if normalized in {"", "."} or normalized != value:
        raise RuntimeError(f"invalid archive member path: {value!r}")
    return normalized


def snapshot_directory(root: Path, include_all: bool) -> dict:
    members: list[dict] = []
    excluded: list[str] = []
    unsupported: list[str] = []
    total_bytes = 0

    for current, directories, filenames in os.walk(
        root, topdown=True, followlinks=False
    ):
        current_path = Path(current)
        kept_directories: list[str] = []
        for directory in sorted(directories):
            path = current_path / directory
            relative = path.relative_to(root).as_posix()
            if not include_all and directory in DEFAULT_EXCLUDED_DIRECTORIES:
                excluded.append(relative)
                continue
            if path.is_symlink():
                unsupported.append(relative)
                continue
            kept_directories.append(directory)
        directories[:] = kept_directories

        sorted_files = sorted(filenames)
        if not kept_directories and not sorted_files and current_path != root:
            members.append(
                {
                    "path": current_path.relative_to(root).as_posix(),
                    "type": "directory",
                }
            )

        for filename in sorted_files:
            path = current_path / filename
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                unsupported.append(relative)
                continue
            if not path.is_file():
                unsupported.append(relative)
                continue
            content = path.read_bytes()
            try:
                content.decode("utf-8")
                encoding = TEXT_FILE_ENCODING
            except UnicodeDecodeError:
                encoding = BINARY_FILE_ENCODING
            total_bytes += len(content)
            members.append(
                {
                    "path": relative,
                    "type": "file",
                    "bytes": len(content),
                    "mode": file_mode(path),
                    "sha256": sha256_bytes(content),
                    "encoding": encoding,
                }
            )

    members.sort(key=lambda item: item["path"])
    return {
        "members": members,
        "excluded": sorted(excluded),
        "unsupported": sorted(unsupported),
        "total_bytes": total_bytes,
    }


def build_zip(root: Path, members: list[dict]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(
        buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for member in members:
            path = root / member["path"]
            if member["type"] == "directory":
                info = zipfile.ZipInfo(member["path"] + "/")
                info.date_time = (1980, 1, 1, 0, 0, 0)
                info.external_attr = ((0o40755 << 16) | 0x10)
                info.compress_type = zipfile.ZIP_STORED
                archive.writestr(info, b"")
                continue
            content = path.read_bytes()
            if len(content) != member["bytes"] or sha256_bytes(content) != member["sha256"]:
                raise RuntimeError(f"source changed after preflight: {member['path']}")
            info = zipfile.ZipInfo(member["path"])
            info.date_time = (1980, 1, 1, 0, 0, 0)
            info.external_attr = (int(member["mode"], 8) & 0xFFFF) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


def read_checked_file(root: Path, member: dict) -> bytes:
    content = (root / member["path"]).read_bytes()
    if (
        len(content) != member["bytes"]
        or sha256_bytes(content) != member["sha256"]
    ):
        raise RuntimeError(f"source changed after preflight: {member['path']}")
    return content


def build_text_directory_content(root: Path, record: dict) -> str:
    file_count = sum(
        1 for member in record["members"] if member["type"] == "file"
    )
    directory_count = len(record["members"]) - file_count
    header = {
        "version": FORMAT_VERSION,
        "kind": "directory",
        "layout": "text",
        "name": root.name,
        "encoding": "cz-readable-v1",
        "file_count": file_count,
        "directory_count": directory_count,
        "total_bytes": record["total_bytes"],
    }
    lines = [FORMAT_VERSION, canonical_json(header)]
    for member in record["members"]:
        if member["type"] == "directory":
            lines.append(
                DIRECTORY_MARKER
                + canonical_json(
                    {"path": member["path"], "type": "directory"}
                )
            )
            continue

        content = read_checked_file(root, member)
        file_metadata = {
            "path": member["path"],
            "type": "file",
            "encoding": member["encoding"],
            "bytes": member["bytes"],
            "mode": member["mode"],
            "sha256": member["sha256"],
        }
        lines.append(FILE_MARKER + canonical_json(file_metadata))
        if member["encoding"] == TEXT_FILE_ENCODING:
            text = content.decode("utf-8")
            for line, ending in split_text_lines(text):
                lines.append(
                    "|" + escape_text(line) + "\t" + ending
                )
        else:
            lines.append("|" + base64.b64encode(content).decode("ascii"))
        lines.append(END_MARKER)
    lines.append("END")
    return "\n".join(lines) + "\n"


def output_for_input(source: Path) -> Path:
    if source.is_dir():
        return source.parent / f"{source.name}.cz.txt"
    return source.parent / f"{source.name}.cz.txt"


def write_package(path: Path, content: str, force: bool) -> None:
    if path_lexists(path) and not force:
        raise RuntimeError(f"output already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    try:
        temporary.write_text(content, encoding="utf-8", newline="")
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def pack_single_file(source: Path, output: Path, photo: bool, force: bool) -> None:
    raw = source.read_bytes()
    if photo:
        archived = zlib.compress(raw, level=9)
        encoded = crockford_encode(archived)
        blocks = encode_blocks(encoded, DEFAULT_BLOCK_SIZE)
        header = {
            "version": FORMAT_VERSION,
            "kind": "file",
            "layout": "blocks",
            "name": source.name,
            "encoding": "crockford32",
            "compression": "zlib",
            "bytes": len(raw),
            "mode": file_mode(source),
            "sha256": sha256_bytes(raw),
            "archive_bytes": len(archived),
            "archive_sha256": sha256_bytes(archived),
            "block_size": DEFAULT_BLOCK_SIZE,
            "block_count": len(blocks),
        }
        body = "\n".join(blocks)
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise RuntimeError(
                "single-line mode requires UTF-8 text; use --photo for compressed block encoding"
            ) from error
        encoded = escape_text(text)
        if unescape_text(encoded) != text or text.encode("utf-8") != raw:
            raise RuntimeError("source is not canonical UTF-8 text")
        header = {
            "version": FORMAT_VERSION,
            "kind": "file",
            "layout": "line",
            "name": source.name,
            "encoding": "escape-v1",
            "bytes": len(raw),
            "mode": file_mode(source),
            "sha256": sha256_bytes(raw),
        }
        body = encoded

    content = (
        FORMAT_VERSION
        + "\n"
        + canonical_json(header)
        + "\n"
        + body
        + "\nEND\n"
    )
    write_package(output, content, force)
    print(f"已生成：{output}")
    print(f"类型：file | encoding={header['encoding']} | bytes={len(raw)}")


def pack_directory_plan(
    source: Path,
    output: Path,
    include_all: bool,
    force: bool,
    photo: bool,
) -> tuple[dict, str]:
    snapshot = snapshot_directory(source, include_all)
    if snapshot["unsupported"]:
        raise RuntimeError(
            "unsupported directory entries (symlinks/special files): "
            + ", ".join(snapshot["unsupported"])
        )
    record = {
        "operation": "pack-directory",
        "source": str(source),
        "output": str(output),
        "include_all": include_all,
        "layout": "blocks" if photo else "text",
        "force": force,
        **snapshot,
    }
    return record, plan_id(record)


def print_pack_directory_plan(record: dict, fingerprint: str) -> None:
    print("CZ 预检：尚未压缩")
    print(f"源目录：{record['source']}")
    print(f"将生成：{record['output']}")
    layout = (
        "photo blocks（zlib + Crockford Base32）"
        if record["layout"] == "blocks"
        else "明文 text（源码按行显示，非 UTF-8 文件用 Base64）"
    )
    print(f"归档布局：{layout}")
    print(
        "收录范围：仅上方源目录内的当前成员；目录外的日志、缓存、"
        "轨迹文件（例如 AppData/Temp 中的运行时产物）不扫描、不打包。"
    )
    print(f"包含成员：{len(record['members'])}")
    for member in record["members"]:
        if member["type"] == "directory":
            print(f"  - {member['path']}\\  [empty directory]")
        else:
            print(
                f"  - {member['path']}  ({member['bytes']} bytes, "
                f"mode={member['mode']}, encoding={member['encoding']})"
            )
    print(f"默认排除：{', '.join(record['excluded']) if record['excluded'] else '无'}")
    print(f"原始大小：{record['total_bytes']} bytes")
    print(f"Plan ID：{fingerprint}")
    print(
        "当前尚未写入文件。确认后带相同选项并使用 --apply --plan-id 执行。"
    )


def apply_pack_directory(
    source: Path,
    output: Path,
    include_all: bool,
    force: bool,
    expected_plan_id: str,
    photo: bool,
) -> None:
    record, fingerprint = pack_directory_plan(
        source, output, include_all, force, photo
    )
    if fingerprint != expected_plan_id:
        raise RuntimeError("Plan ID changed; rerun preflight before packing.")
    if path_lexists(output) and not force:
        raise RuntimeError(f"output already exists: {output}")

    if photo:
        archive_bytes = build_zip(source, record["members"])
        _, current_fingerprint = pack_directory_plan(
            source, output, include_all, force, photo
        )
        if current_fingerprint != expected_plan_id:
            raise RuntimeError(
                "source changed while packing; rerun preflight before packing"
            )
        encoded = crockford_encode(archive_bytes)
        blocks = encode_blocks(encoded, DEFAULT_BLOCK_SIZE)
        header = {
            "version": FORMAT_VERSION,
            "kind": "directory",
            "layout": "blocks",
            "name": source.name,
            "encoding": "crockford32",
            "compression": "zip-deflate",
            "archive_bytes": len(archive_bytes),
            "archive_sha256": sha256_bytes(archive_bytes),
            "block_size": DEFAULT_BLOCK_SIZE,
            "block_count": len(blocks),
            "members": record["members"],
        }
        content = (
            FORMAT_VERSION
            + "\n"
            + canonical_json(header)
            + "\n"
            + "\n".join(blocks)
            + "\nEND\n"
        )
    else:
        content = build_text_directory_content(source, record)
        _, current_fingerprint = pack_directory_plan(
            source, output, include_all, force, photo
        )
        if current_fingerprint != expected_plan_id:
            raise RuntimeError(
                "source changed while packing; rerun preflight before packing"
            )
    write_package(output, content, force)
    print(f"已生成：{output}")
    print(
        f"类型：directory | members={len(record['members'])} | "
        f"layout={record['layout']} | bytes={record['total_bytes']}"
    )


def parse_archive_text(text: str) -> dict:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) < 3 or lines[0] != FORMAT_VERSION or lines[-1] != "END":
        raise RuntimeError("invalid CZ archive envelope")
    try:
        header = json.loads(lines[1])
    except json.JSONDecodeError as error:
        raise RuntimeError("invalid CZ header JSON") from error
    if not isinstance(header, dict):
        raise RuntimeError("invalid CZ header JSON object")
    if header.get("version") != FORMAT_VERSION:
        raise RuntimeError("unsupported CZ version")
    layout = header.get("layout")
    body_lines = lines[2:-1]
    if layout == "line":
        if header.get("kind") != "file":
            raise RuntimeError("line layout must describe a file archive")
        if len(body_lines) != 1:
            raise RuntimeError("line layout must contain exactly one payload line")
        payload = body_lines[0]
        decoded_text = unescape_text(payload)
        raw = decoded_text.encode("utf-8")
        if len(raw) != header.get("bytes") or sha256_bytes(raw) != header.get("sha256"):
            raise RuntimeError("file size or SHA-256 mismatch")
        return {"header": header, "file_bytes": raw}
    if layout == "text":
        if header.get("kind") != "directory":
            raise RuntimeError("text layout must describe a directory archive")
        if header.get("encoding") != "cz-readable-v1":
            raise RuntimeError("unsupported text layout encoding")
        return parse_text_directory_package(header, body_lines)
    if layout != "blocks":
        raise RuntimeError(f"unsupported payload layout: {layout}")
    if header.get("kind") not in {"file", "directory"}:
        raise RuntimeError(f"unsupported archive kind: {header.get('kind')}")

    encoded = decode_blocks(body_lines, int(header["block_count"]))
    archive_bytes = crockford_decode(encoded)
    if len(archive_bytes) != header.get("archive_bytes"):
        raise RuntimeError("archive size mismatch")
    if sha256_bytes(archive_bytes) != header.get("archive_sha256"):
        raise RuntimeError("archive SHA-256 mismatch")

    kind = header.get("kind")
    if kind == "file":
        raw = zlib.decompress(archive_bytes)
        if len(raw) != header.get("bytes") or sha256_bytes(raw) != header.get("sha256"):
            raise RuntimeError("file size or SHA-256 mismatch")
        return {"header": header, "file_bytes": raw}
    if kind == "directory":
        return {"header": header, "zip_bytes": archive_bytes}
    raise RuntimeError(f"unsupported archive kind: {kind}")


def validate_text_file_metadata(value: object) -> dict:
    if not isinstance(value, dict):
        raise RuntimeError("file section metadata must be a JSON object")
    expected_keys = {"path", "type", "encoding", "bytes", "mode", "sha256"}
    if set(value) != expected_keys:
        raise RuntimeError("invalid file section metadata fields")
    path = validate_member_name(value.get("path"))
    if value.get("type") != "file":
        raise RuntimeError(f"invalid file section type: {path}")
    encoding = value.get("encoding")
    if encoding not in {TEXT_FILE_ENCODING, BINARY_FILE_ENCODING}:
        raise RuntimeError(f"unsupported file encoding for {path}: {encoding}")
    size = value.get("bytes")
    if type(size) is not int or size < 0:
        raise RuntimeError(f"invalid byte size for {path}")
    mode = value.get("mode")
    if not isinstance(mode, str) or not re.fullmatch(r"[0-7]{3,6}", mode):
        raise RuntimeError(f"invalid file mode for {path}")
    sha256 = value.get("sha256")
    if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise RuntimeError(f"invalid SHA-256 for {path}")
    return {
        "path": path,
        "type": "file",
        "encoding": encoding,
        "bytes": size,
        "mode": mode,
        "sha256": sha256,
    }


def parse_text_directory_package(
    header: dict, body_lines: list[str]
) -> dict:
    members: list[dict] = []
    file_map: dict[str, bytes] = {}
    seen: set[str] = set()
    current: dict | None = None
    content_lines: list[str] = []

    def finish_file() -> None:
        nonlocal current, content_lines
        if current is None:
            raise RuntimeError("unexpected file section end")
        path = current["path"]
        if path in seen:
            raise RuntimeError(f"duplicate member path: {path}")
        if current["encoding"] == TEXT_FILE_ENCODING:
            pieces: list[str] = []
            for encoded_line in content_lines:
                if not encoded_line.startswith("|"):
                    raise RuntimeError(f"invalid text content line for {path}")
                payload = encoded_line[1:]
                if "\t" not in payload:
                    raise RuntimeError(f"missing newline marker for {path}")
                body, ending = payload.rsplit("\t", 1)
                if ending not in LINE_ENDINGS:
                    raise RuntimeError(f"unknown newline marker for {path}")
                pieces.append(unescape_text(body))
                pieces.append(LINE_ENDINGS[ending])
            raw = "".join(pieces).encode("utf-8")
        else:
            if len(content_lines) != 1 or not content_lines[0].startswith("|"):
                raise RuntimeError(f"invalid Base64 section for {path}")
            encoded = content_lines[0][1:]
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError) as error:
                raise RuntimeError(f"invalid Base64 content for {path}") from error
        if (
            len(raw) != current["bytes"]
            or sha256_bytes(raw) != current["sha256"]
        ):
            raise RuntimeError(f"file size or SHA-256 mismatch: {path}")
        seen.add(path)
        members.append(
            {
                "path": path,
                "type": "file",
                "encoding": current["encoding"],
                "bytes": current["bytes"],
                "mode": current["mode"],
                "sha256": current["sha256"],
            }
        )
        file_map[path] = raw
        current = None
        content_lines = []

    for line in body_lines:
        if current is not None:
            if line == END_MARKER:
                finish_file()
            elif line.startswith("|"):
                content_lines.append(line)
            else:
                raise RuntimeError(
                    f"invalid content line in file section: {current['path']}"
                )
            continue

        if line.startswith(FILE_MARKER):
            try:
                metadata = json.loads(line[len(FILE_MARKER) :])
            except json.JSONDecodeError as error:
                raise RuntimeError("invalid file section metadata JSON") from error
            current = validate_text_file_metadata(metadata)
            content_lines = []
            continue
        if line.startswith(DIRECTORY_MARKER):
            try:
                metadata = json.loads(line[len(DIRECTORY_MARKER) :])
            except json.JSONDecodeError as error:
                raise RuntimeError("invalid directory section metadata JSON") from error
            if not isinstance(metadata, dict) or set(metadata) != {"path", "type"}:
                raise RuntimeError("invalid directory section metadata fields")
            if metadata.get("type") != "directory":
                raise RuntimeError("invalid directory section type")
            path = validate_member_name(metadata.get("path"))
            if path in seen:
                raise RuntimeError(f"duplicate member path: {path}")
            seen.add(path)
            members.append({"path": path, "type": "directory"})
            continue
        if line == END_MARKER:
            raise RuntimeError("unexpected file section end")
        raise RuntimeError("invalid directory text section")

    if current is not None:
        raise RuntimeError(f"unterminated file section: {current['path']}")

    file_count = sum(1 for member in members if member["type"] == "file")
    directory_count = len(members) - file_count
    total_bytes = sum(
        member["bytes"] for member in members if member["type"] == "file"
    )
    if (
        header.get("file_count") != file_count
        or header.get("directory_count") != directory_count
        or header.get("total_bytes") != total_bytes
    ):
        raise RuntimeError("directory section counts do not match header")

    header["members"] = members
    return {
        "header": header,
        "members": members,
        "file_map": file_map,
    }


def validate_directory_package(header: dict, zip_bytes: bytes) -> None:
    members = header.get("members")
    if not isinstance(members, list):
        raise RuntimeError("directory manifest missing members")
    expected_names: dict[str, dict] = {}
    for member in members:
        path = validate_member_name(member.get("path"))
        if path in expected_names:
            raise RuntimeError(f"duplicate member path: {path}")
        expected_names[path] = member

    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
    except zipfile.BadZipFile as error:
        raise RuntimeError("invalid embedded ZIP archive") from error
    with archive:
        zip_names = {}
        for info in archive.infolist():
            raw_name = info.filename.rstrip("/")
            safe_name = validate_member_name(raw_name)
            if safe_name in zip_names:
                raise RuntimeError(f"duplicate ZIP member: {safe_name}")
            zip_names[safe_name] = info

        if set(zip_names) != set(expected_names):
            raise RuntimeError("ZIP members do not match the CZ manifest")

        for path, member in expected_names.items():
            info = zip_names[path]
            if member["type"] == "directory":
                if not info.is_dir():
                    raise RuntimeError(f"member is not a directory: {path}")
                continue
            if member["type"] != "file" or info.is_dir():
                raise RuntimeError(f"member is not a file: {path}")
            content = archive.read(info)
            if len(content) != member["bytes"] or sha256_bytes(content) != member["sha256"]:
                raise RuntimeError(f"member content mismatch: {path}")


def inspect_archive(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    parsed = parse_archive_text(text)
    header = parsed["header"]
    if header["kind"] == "directory" and header.get("layout") == "blocks":
        validate_directory_package(header, parsed["zip_bytes"])
    return parsed


def inspect_plan(
    archive: Path,
    output: Path,
    force: bool,
    parsed: dict,
) -> tuple[dict, str]:
    header = parsed["header"]
    archive_stat = archive.stat()
    target_state = describe_target(output)
    record = {
        "operation": "unpack",
        "archive": str(archive),
        "archive_size": archive_stat.st_size,
        "archive_mtime_ns": archive_stat.st_mtime_ns,
        "archive_file_sha256": sha256_bytes(archive.read_bytes()),
        "output": str(output),
        "output_exists": target_state["exists"],
        "target_state": target_state,
        "force": force,
        "kind": header["kind"],
        "layout": header.get("layout"),
        "name": header["name"],
        "members": header.get("members"),
    }
    return record, plan_id(record)


def print_unpack_plan(record: dict, fingerprint: str) -> None:
    print("CUZ 预检：尚未还原")
    print(f"压缩包：{record['archive']}")
    print(f"类型：{record['kind']}")
    layout_labels = {
        "text": "text（明文可读）",
        "blocks": "blocks（压缩分块）",
        "line": "line（明文转义）",
    }
    print(
        f"归档布局：{layout_labels.get(record['layout'], record['layout'])}"
    )
    print(f"原始名称：{record['name']}")
    print(f"还原目标：{record['output']}")
    if record["kind"] == "directory":
        print(f"成员数量：{len(record['members'])}")
        for member in record["members"]:
            if member["type"] == "directory":
                print(f"  - {member['path']}\\  [empty directory]")
            else:
                encoding = (
                    f", encoding={member['encoding']}"
                    if member.get("encoding")
                    else ""
                )
                print(
                    f"  - {member['path']}  ({member['bytes']} bytes, "
                    f"mode={member['mode']}{encoding})"
                )
    if record["output_exists"]:
        print("冲突：目标已存在；需要显式使用 --force")
    else:
        print("冲突：无")
    print(f"Plan ID：{fingerprint}")
    print("当前尚未写入文件。确认后使用 --apply --plan-id 执行。")


def resolve_unpack_output(archive: Path, explicit: Path | None, name: str) -> Path:
    safe_name = validate_member_name(name)
    if "/" in safe_name:
        raise RuntimeError("archive top-level name must be a basename")
    if explicit is None:
        return archive.parent / safe_name
    output = explicit.expanduser().resolve()
    if output == archive or output in archive.parents:
        raise RuntimeError("restore target cannot contain or replace the archive")
    return output


def apply_unpack(
    archive: Path,
    output: Path,
    force: bool,
    expected_plan_id: str,
) -> None:
    parsed = inspect_archive(archive)
    record, fingerprint = inspect_plan(archive, output, force, parsed)
    if fingerprint != expected_plan_id:
        raise RuntimeError("Plan ID changed; rerun preflight before restoring.")
    if path_lexists(output) and not force:
        raise RuntimeError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    header = parsed["header"]

    if header["kind"] == "file":
        temporary = output.parent / f".{output.name}.{uuid.uuid4().hex}.tmp"
        try:
            temporary.write_bytes(parsed["file_bytes"])
            restore_mode(temporary, header.get("mode", "100644"))
            ensure_target_unchanged(output, record["target_state"])
            replace_with_staged(temporary, output)
        finally:
            if temporary.exists():
                temporary.unlink()
    else:
        stage = Path(
            tempfile.mkdtemp(prefix=f".{output.name}.cuz-stage-", dir=str(output.parent))
        )
        try:
            if header.get("layout") == "text":
                for member in header["members"]:
                    relative = validate_member_name(member["path"])
                    target = stage / relative
                    if member["type"] == "directory":
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(parsed["file_map"][relative])
                    restore_mode(target, member.get("mode", "100644"))
            elif header.get("layout") == "blocks":
                with zipfile.ZipFile(
                    io.BytesIO(parsed["zip_bytes"]), "r"
                ) as zip_archive:
                    for member in header["members"]:
                        relative = validate_member_name(member["path"])
                        target = stage / relative
                        if member["type"] == "directory":
                            target.mkdir(parents=True, exist_ok=True)
                            continue
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(zip_archive.read(relative))
                        restore_mode(target, member.get("mode", "100644"))
            else:
                raise RuntimeError("unsupported directory archive layout")
            ensure_target_unchanged(output, record["target_state"])
            replace_with_staged(stage, output)
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    print(f"已还原：{output}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pack or restore CZ2 text archives.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    pack = subparsers.add_parser("pack")
    pack.add_argument("source", type=Path)
    pack.add_argument("--output", type=Path)
    pack.add_argument("--photo", action="store_true")
    pack.add_argument("--include-all", action="store_true")
    pack.add_argument("--force", action="store_true")
    pack.add_argument("--apply", action="store_true")
    pack.add_argument("--plan-id")

    unpack = subparsers.add_parser("unpack")
    unpack.add_argument("archive", type=Path)
    unpack.add_argument("--output", type=Path)
    unpack.add_argument("--force", action="store_true")
    unpack.add_argument("--apply", action="store_true")
    unpack.add_argument("--plan-id")
    return parser.parse_args()


def command_pack(arguments: argparse.Namespace) -> int:
    source = arguments.source.expanduser().resolve()
    if not source.exists():
        raise RuntimeError(f"source not found: {source}")
    output = (
        arguments.output.expanduser().resolve()
        if arguments.output
        else output_for_input(source)
    )
    if source.is_file():
        if source.name.endswith(".cz.txt"):
            raise RuntimeError("input is already a .cz.txt package")
        if output == source:
            raise RuntimeError("archive output cannot replace the input file")
        if path_lexists(output) and not arguments.force:
            raise RuntimeError(f"output already exists: {output}")
        pack_single_file(source, output, arguments.photo, arguments.force)
        return 0

    if not source.is_dir():
        raise RuntimeError("source must be a regular file or directory")
    if output == source or source in output.parents:
        raise RuntimeError("directory archive output must be outside the source directory")
    record, fingerprint = pack_directory_plan(
        source,
        output,
        arguments.include_all,
        arguments.force,
        arguments.photo,
    )
    if arguments.apply:
        if not arguments.plan_id:
            raise RuntimeError("--apply requires --plan-id from preflight")
        apply_pack_directory(
            source,
            output,
            arguments.include_all,
            arguments.force,
            arguments.plan_id,
            arguments.photo,
        )
        return 0
    if arguments.plan_id:
        raise RuntimeError("--plan-id is only valid with --apply")
    print_pack_directory_plan(record, fingerprint)
    return 0


def command_unpack(arguments: argparse.Namespace) -> int:
    archive = arguments.archive.expanduser().resolve()
    if not archive.is_file():
        raise RuntimeError(f"archive not found: {archive}")
    parsed = inspect_archive(archive)
    header = parsed["header"]
    output = resolve_unpack_output(archive, arguments.output, header["name"])
    record, fingerprint = inspect_plan(
        archive,
        output,
        arguments.force,
        parsed,
    )
    if arguments.apply:
        if not arguments.plan_id:
            raise RuntimeError("--apply requires --plan-id from preflight")
        apply_unpack(archive, output, arguments.force, arguments.plan_id)
        return 0
    if arguments.plan_id:
        raise RuntimeError("--plan-id is only valid with --apply")
    print_unpack_plan(record, fingerprint)
    return 0


def main() -> int:
    arguments = parse_args()
    try:
        if arguments.command == "pack":
            return command_pack(arguments)
        return command_unpack(arguments)
    except Exception as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
