from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def request_markdown_path(request_path: str | Path) -> Path:
    """Return the Markdown view path paired with a raw request log."""
    path = Path(request_path)
    return path.with_suffix(".md")


def _anchor(text: str) -> str:
    """Build the simple ASCII anchor used by generated headings."""
    value = re.sub(r"[^a-z0-9]+", "-", text.strip().lower())
    return value.strip("-")


def top_anchor(exchange_id: str) -> str:
    return _anchor(f"LLM Request {exchange_id}")


def message_anchor(index: int, role: str) -> str:
    return _anchor(f"{index:02d} {role}")


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def _image_placeholder(image: Any) -> str:
    detail = None
    if isinstance(image, dict):
        url = image.get("url")
        detail = image.get("detail")
    else:
        url = image

    suffix = f", detail={detail}" if detail else ""
    if isinstance(url, str) and url.startswith("data:"):
        media_type = url.split(",", 1)[0]
        return f"[image: {media_type}, {len(url)} chars{suffix}]"
    if isinstance(url, str):
        return f"[image: {url}{suffix}]"
    return f"[image{suffix}]"


def _render_content(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content.replace("\r\n", "\n").replace("\r", "\n")
    if not isinstance(content, list):
        return _json_text(content)

    parts = []
    for item in content:
        if isinstance(item, str):
            parts.append(item)
            continue
        if not isinstance(item, dict):
            parts.append(_json_text(item))
            continue

        item_type = item.get("type")
        if item_type in ("text", "input_text") and isinstance(item.get("text"), str):
            parts.append(item["text"])
        elif item_type in ("image_url", "input_image"):
            image = item.get("image_url") or item.get("url")
            parts.append(_image_placeholder(image))
        else:
            parts.append(_json_text(item))
    rendered = "\n".join(parts)
    return rendered.replace("\r\n", "\n").replace("\r", "\n")


def _line_count(content: str) -> int:
    return len(content.split("\n"))


def _code_fence(content: str, language: str) -> list[str]:
    longest = max((len(match.group(0)) for match in re.finditer(r"`+", content)), default=0)
    fence = "`" * max(4, longest + 1)
    lines = [f"{fence}{language}"]
    lines.extend(content.split("\n"))
    lines.append(fence)
    return lines


def render_request_markdown(
    payload: dict[str, Any],
    *,
    exchange_id: str,
    timestamp: str,
    session: str,
    model: str,
    stream: bool,
    raw_filename: str | None = None,
) -> str:
    """Render one captured LLM request payload as a readable Markdown document."""
    raw_filename = raw_filename or f"{exchange_id}_req.txt"
    top = top_anchor(exchange_id)

    lines = [
        f"# LLM Request {exchange_id}",
        "",
        f"- Timestamp: `{timestamp}`",
        f"- Session: `{session}`",
        f"- Model: `{model}`",
        f"- Stream: `{stream}`",
    ]
    if "temperature" in payload:
        lines.append(f"- Temperature: `{payload['temperature']}`")
    if "timeout" in payload:
        lines.append(f"- Timeout: `{payload['timeout']}`")

    messages = payload.get("messages")
    if not isinstance(messages, list):
        messages = []

    lines.append(f"- Messages: `{len(messages)}`")
    lines.append(f"- Raw payload: [{raw_filename}]({raw_filename})")
    lines.extend(["", "## Message overview"])

    rendered_messages = []
    for index, message in enumerate(messages, start=1):
        if not isinstance(message, dict):
            role = "unknown"
            content = _json_text(message)
            message = {"role": role, "content": message}
        else:
            role = str(message.get("role") or "unknown")
            content = _render_content(message.get("content"))

        lines_count = _line_count(content)
        anchor = message_anchor(index, role)
        unit = "line" if lines_count == 1 else "lines"
        lines.append(
            f"- [{index:02d} {role}](#{anchor}) — "
            f"{len(content)} chars / {lines_count} {unit}"
        )
        rendered_messages.append((index, role, content, lines_count, message))

    for index, role, content, lines_count, message in rendered_messages:
        unit = "line" if lines_count == 1 else "lines"
        lines.extend(
            [
                "",
                f'## <a href="#{top}" title="返回顶部"><small>↑</small></a>'
                f"&nbsp;{index:02d} {role}",
                "",
                f"- {len(content)} chars / {lines_count} {unit}",
                "",
            ]
        )
        if content:
            lines.extend(_code_fence(content, "text"))

        tool_calls = message.get("tool_calls")
        if tool_calls:
            lines.extend(["", "Tool calls:", ""])
            lines.extend(_code_fence(_json_text(tool_calls), "json"))

        function_call = message.get("function_call")
        if function_call:
            lines.extend(["", "Function call:", ""])
            lines.extend(_code_fence(_json_text(function_call), "json"))

    return "\n".join(lines) + "\n"


def write_request_markdown(request_path: str | Path, content: str) -> Path:
    """Write a rendered request next to its raw request file."""
    markdown_path = request_markdown_path(request_path)
    with markdown_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    return markdown_path
