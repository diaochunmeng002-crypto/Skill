#!/usr/bin/env python3
"""List installed personal Codex skills with one concise purpose each."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")


DEFAULT_REPO = "diaochunmeng002-crypto/Skill"
DEFAULT_REF = "main"
SKILL_META = {
    "ca": ("Code Entry (代码入口)", "Code Analyze", "一次分析生成阅读地图、调用栈、结构图和时序图"),
    "cd": ("Code Entry (代码入口)", "Code Debug", "分析启动入口并支持 --debugwait"),
    "ch": ("Code Entry (代码入口)", "Code How to Run", "生成项目的最短运行说明"),
    "cb": ("Debugging (调试)", "Code Breakpoint", "根据断点清单操作 Visual Studio 断点"),
    "cbp": ("Debugging (调试)", "Code Breakpoint Planner", "根据目标和分析来源生成断点 manifest"),
    "cdl": ("Debugging (调试)", "Code Debug Launch", "生成 Visual Studio Python F5 启动适配器"),
    "cq": ("Development Support (开发辅助)", "Code Quiz", "基于真实项目生成少量系统级面试问答 Markdown（答案折叠）"),
    "clg": ("Development Support (开发辅助)", "Code LLM Logging", "采集 LLM 输入输出并生成请求 Markdown"),
    "ct": ("Development Support (开发辅助)", "Code Translator", "把 TXT/Markdown 自然语言翻译为中文并生成 _cn 副本"),
    "cz": ("Development Support (开发辅助)", "Code Zip", "把文件或目录无损打包为可读的 CZ2 明文归档"),
    "cuz": ("Development Support (开发辅助)", "Code Unzip", "校验并还原 CZ2 文件或目录归档"),
    "cbk": ("Repository Management (仓库管理)", "Code Backup", "把相对基线的变更文件复制到仓库同级时间戳目录"),
    "cs": ("Repository Management (仓库管理)", "Code Sync", "把当前 Skills 项目的本地 skills 同步到目标 Agent"),
    "cm": ("Repository Management (仓库管理)", "Code Manual", "列出 Git 仓库与本机 skill 状态"),
}
GROUP_ORDER = (
    "Code Entry (代码入口)",
    "Debugging (调试)",
    "Development Support (开发辅助)",
    "Repository Management (仓库管理)",
    "其他",
)
SKILL_ORDER = {name: index for index, name in enumerate(SKILL_META)}


def default_skills_root() -> Path:
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        return Path(codex_home).expanduser() / "skills"
    return Path.home() / ".codex" / "skills"


def default_catalog_root() -> Path | None:
    configured = os.environ.get("CM_CATALOG_ROOT")
    if configured:
        return Path(configured).expanduser()

    repo_root = Path(__file__).resolve().parents[3]
    if (
        (repo_root / "AGENTS.md").is_file()
        and (repo_root / "skills" / "cm" / "SKILL.md").is_file()
    ):
        return repo_root / "skills"
    return None


def read_frontmatter(skill_file: Path) -> dict[str, str]:
    try:
        lines = skill_file.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return {}

    if not lines or lines[0].strip() != "---":
        return {}

    values: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def first_sentence(text: str, limit: int = 72) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return "个人 skill"

    sentence = re.split(r"(?<=[。.!?])\s+|；", cleaned, maxsplit=1)[0]
    sentence = sentence.rstrip("。.!?")
    if len(sentence) > limit:
        sentence = sentence[: limit - 1].rstrip() + "…"
    return sentence


def format_skill(name: str, description: str) -> str:
    metadata = SKILL_META.get(name)
    if metadata:
        return f"{name.upper()}({metadata[1]}) — {metadata[2]}"
    return f"{name.upper()} — {description}"


def collect_local_skills(root: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    if not root.is_dir():
        return entries

    for directory in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if not directory.is_dir() or directory.name.startswith("."):
            continue
        skill_file = directory / "SKILL.md"
        if not skill_file.is_file():
            continue

        frontmatter = read_frontmatter(skill_file)
        name = frontmatter.get("name") or directory.name
        metadata = SKILL_META.get(name)
        entries[name] = (
            metadata[2]
            if metadata
            else first_sentence(frontmatter.get("description", ""))
        )
    return entries


def request_text(url: str, timeout: float) -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "cm-code-manual/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def fetch_github_catalog(
    repo: str, ref: str, timeout: float
) -> tuple[dict[str, str], str | None]:
    tree_url = (
        f"https://api.github.com/repos/{repo}/git/trees/"
        f"{quote(ref, safe='')}?recursive=1"
    )
    try:
        payload = json.loads(request_text(tree_url, timeout))
        paths = []
        for item in payload.get("tree", []):
            path = item.get("path", "")
            match = re.fullmatch(r"skills/([^/]+)/SKILL\.md", path)
            if match and not match.group(1).startswith("."):
                paths.append((match.group(1), path))
    except (HTTPError, URLError, OSError, ValueError, KeyError) as error:
        return {}, str(error)

    catalog: dict[str, str] = {}
    for name, path in sorted(paths):
        metadata = SKILL_META.get(name)
        if metadata:
            catalog[name] = metadata[2]
            continue

        raw_url = (
            f"https://raw.githubusercontent.com/{repo}/"
            f"{quote(ref, safe='/')}/{quote(path, safe='/')}"
        )
        try:
            frontmatter_text = request_text(raw_url, timeout)
            description = ""
            for line in frontmatter_text.splitlines():
                if line.startswith("description:"):
                    description = line.split(":", 1)[1].strip().strip("\"'")
                    break
            catalog[name] = first_sentence(description or "远端 skill")
        except (HTTPError, URLError, OSError, ValueError):
            catalog[name] = "远端 skill"
    return catalog, None


def load_catalog(
    catalog_root: Path | None,
    repo: str,
    ref: str,
    timeout: float,
    refresh: bool,
) -> tuple[dict[str, str], bool, str | None]:
    if not refresh and catalog_root is not None:
        return collect_local_skills(catalog_root.expanduser()), True, None
    if not refresh:
        return {}, False, None
    catalog, error = fetch_github_catalog(repo, ref, timeout)
    return catalog, error is None, error


def skill_group(name: str) -> str:
    metadata = SKILL_META.get(name)
    return metadata[0] if metadata else "其他"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "List personal Codex skills from local data; use --refresh to fetch "
            "the GitHub catalog."
        )
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=default_skills_root(),
        help="skills directory (defaults to $CODEX_HOME/skills)",
    )
    parser.add_argument(
        "--catalog-root",
        type=Path,
        default=default_catalog_root(),
        help=(
            "local skills catalog (defaults to CM_CATALOG_ROOT, then the "
            "current Skills repository when available)"
        ),
    )
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub owner/repository")
    parser.add_argument("--ref", default=DEFAULT_REF, help="Git branch or tag")
    parser.add_argument(
        "--timeout", type=float, default=6.0, help="GitHub request timeout in seconds"
    )
    network = parser.add_mutually_exclusive_group()
    network.add_argument(
        "--refresh",
        action="store_true",
        help="explicitly fetch the Git catalog from GitHub",
    )
    network.add_argument(
        "--offline",
        action="store_true",
        help="compatibility flag; local-only lookup is already the default",
    )
    arguments = parser.parse_args()

    local = collect_local_skills(arguments.root.expanduser())
    catalog, remote_available, remote_error = load_catalog(
        arguments.catalog_root,
        arguments.repo,
        arguments.ref,
        arguments.timeout,
        arguments.refresh,
    )

    names = sorted(
        set(local) | set(catalog),
        key=lambda name: (SKILL_ORDER.get(name, 10_000), name.lower()),
    )
    if not names:
        print(f"No personal skills found in {arguments.root}", file=sys.stderr)
        return 1

    grouped: dict[str, list[tuple[str, str, str]]] = {
        group: [] for group in GROUP_ORDER
    }
    for name in names:
        if remote_available:
            if name in local and name in catalog:
                status = "[已装]"
            elif name in catalog:
                status = "[未装]"
            else:
                status = "[本地]"
        else:
            status = "[已装]"
        description = catalog.get(name) or local.get(name) or "个人 skill"
        grouped[skill_group(name)].append((name, description, status))

    first_group = True
    for group in GROUP_ORDER:
        entries = grouped[group]
        if not entries:
            continue
        if not first_group:
            print()
        first_group = False
        print(group)
        for name, description, status in entries:
            print(f"  {status} {format_skill(name, description)}")

    if remote_error:
        print(
            "提示：GitHub 索引不可用，仅显示本机 skill。",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
