#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    from .llm_exchange_markdown import (
        render_request_markdown,
        write_request_markdown,
    )
except ImportError:
    from llm_exchange_markdown import (
        render_request_markdown,
        write_request_markdown,
    )


def load_request_file(path: str | Path) -> tuple[dict[str, Any], dict[str, str]]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    marker = "## Request payload"

    if marker in text:
        prefix, payload_text = text.split(marker, 1)
        metadata = {}
        for line in prefix.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            if key in {"timestamp", "session", "model", "stream"}:
                metadata[key] = value.strip()
        payload = json.loads(payload_text.strip())
    else:
        metadata = {}
        payload = json.loads(text)

    if not isinstance(payload, dict):
        raise ValueError(f"Request payload is not a JSON object: {path}")
    return payload, metadata


def _bool_value(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def render_file(path: str | Path) -> Path:
    request_path = Path(path)
    payload, metadata = load_request_file(request_path)
    exchange_id = request_path.stem.removesuffix("_req")

    markdown = render_request_markdown(
        payload,
        exchange_id=exchange_id,
        timestamp=metadata.get("timestamp", ""),
        session=metadata.get("session", request_path.parent.name),
        model=metadata.get("model", str(payload.get("model") or "unknown")),
        stream=_bool_value(metadata.get("stream", payload.get("stream", False))),
        raw_filename=request_path.name,
    )
    return write_request_markdown(request_path, markdown)


def request_files(paths: list[str]) -> list[Path]:
    files = []
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_dir():
            files.extend(sorted(path.rglob("*_req.txt")))
        else:
            files.append(path)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render raw *_req.txt logs as readable sibling *_req.md files."
    )
    parser.add_argument("paths", nargs="+", help="Request file(s) or directories")
    args = parser.parse_args(argv)

    files = request_files(args.paths)
    if not files:
        parser.error("no *_req.txt files found")

    failed = False
    for path in files:
        try:
            rendered = render_file(path)
        except Exception as err:
            failed = True
            print(f"ERROR {path}: {err}")
        else:
            print(rendered)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
