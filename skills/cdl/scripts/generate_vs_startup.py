#!/usr/bin/env python3
"""Generate a minimal Visual Studio F5 startup adapter for a Python project."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
EXCLUDED_PACKAGE_DIRS = {
    "build",
    "dist",
    "node_modules",
    "scripts",
    "study",
    "test",
    "tests",
    "venv",
}

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")


@dataclass(frozen=True)
class Entry:
    mode: str
    target: str
    source: str


def parse_dotted(value: str, label: str) -> tuple[str, ...]:
    parts = tuple(value.split("."))
    if not parts or any(not IDENTIFIER.fullmatch(part) for part in parts):
        raise RuntimeError(f"错误：{label} 不是有效的 Python 标识符：{value}")
    return parts


def module_entry(value: str, source: str) -> Entry:
    parse_dotted(value, "--module")
    return Entry("module", value, source)


def callable_entry(value: str, source: str) -> Entry:
    module_name, separator, attributes = value.partition(":")
    if not separator or not attributes:
        raise RuntimeError(
            f"错误：--callable 必须使用 module:function 格式：{value}"
        )
    parse_dotted(module_name, "--callable module")
    parse_dotted(attributes, "--callable function")
    return Entry("callable", value, source)


def discover_pyproject_scripts(root: Path) -> list[tuple[str, str]]:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return []
    try:
        import tomllib
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "错误：自动识别 pyproject.toml 需要 Python 3.11+；请显式传入 --module 或 --callable。"
        ) from error

    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise RuntimeError(f"错误：无法解析 {pyproject}：{error}") from error

    scripts: list[tuple[str, str]] = []
    project_scripts = data.get("project", {}).get("scripts", {})
    if isinstance(project_scripts, dict):
        scripts.extend(
            (str(name), target)
            for name, target in project_scripts.items()
            if isinstance(target, str) and ":" in target
        )

    poetry_scripts = data.get("tool", {}).get("poetry", {}).get("scripts", {})
    if isinstance(poetry_scripts, dict):
        scripts.extend(
            (str(name), target)
            for name, target in poetry_scripts.items()
            if isinstance(target, str) and ":" in target
        )

    return sorted(set(scripts))


def discover_module_entries(root: Path) -> list[Entry]:
    candidates: dict[str, Entry] = {}
    for search_root in (root, root / "src"):
        if not search_root.is_dir():
            continue
        for directory in sorted(search_root.iterdir(), key=lambda item: item.name):
            if (
                directory.is_dir()
                and IDENTIFIER.fullmatch(directory.name)
                and directory.name not in EXCLUDED_PACKAGE_DIRS
                and (directory / "__main__.py").is_file()
            ):
                candidates[directory.name] = module_entry(
                    directory.name, str((directory / "__main__.py").relative_to(root))
                )
    return [candidates[name] for name in sorted(candidates)]


def detect_entry(root: Path) -> Entry:
    scripts = discover_pyproject_scripts(root)
    unique_targets = sorted({target for _, target in scripts})
    if len(unique_targets) == 1:
        target = unique_targets[0]
        names = ", ".join(name for name, value in scripts if value == target)
        return callable_entry(target, f"pyproject.toml scripts: {names}")
    if len(unique_targets) > 1:
        details = "\n".join(f"  - {name} = {target}" for name, target in scripts)
        raise RuntimeError(
            "错误：发现多个控制台入口，请显式传入 --callable。\n" + details
        )

    modules = discover_module_entries(root)
    if len(modules) == 1:
        return modules[0]
    if len(modules) > 1:
        details = "\n".join(
            f"  - {entry.target} ({entry.source})" for entry in modules
        )
        raise RuntimeError(
            "错误：发现多个可执行包，请显式传入 --module。\n" + details
        )
    raise RuntimeError(
        "错误：无法自动确定入口。请检查项目文档后显式传入 --module 或 --callable；"
        "如果已有可直接运行的 main.py/app.py，直接把它设为 Visual Studio Startup Item 即可。"
    )


def output_path(root: Path, value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise RuntimeError(
            f"错误：启动文件必须位于项目目录内：{resolved}"
        ) from error
    if resolved.exists() and not resolved.is_file():
        raise RuntimeError(f"错误：输出路径不是文件：{resolved}")
    return resolved


def working_directory(root: Path, value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise RuntimeError(
            f"错误：工作目录必须位于项目目录内：{resolved}"
        ) from error
    if not resolved.is_dir():
        raise RuntimeError(f"错误：工作目录不存在：{resolved}")
    return resolved


def render_adapter(
    root: Path, output: Path, working_dir: Path, entry: Entry
) -> str:
    relative_output = output.relative_to(root)
    parent_index = len(relative_output.parts) - 1
    relative_working = working_dir.relative_to(root)
    working_expression = "PROJECT_ROOT"
    if relative_working != Path("."):
        working_expression = (
            f'PROJECT_ROOT / "{relative_working.as_posix()}"'
        )

    search_roots = ["PROJECT_ROOT"]
    if (root / "src").is_dir():
        search_roots.append('PROJECT_ROOT / "src"')
    search_root_lines = "\n".join(f"    {item}," for item in search_roots)

    imports = ["from pathlib import Path", "import os", "import sys"]
    if entry.mode == "module":
        imports.append("import runpy")
    else:
        imports.insert(1, "from importlib import import_module")

    if entry.mode == "module":
        quoted_module = f'"{entry.target}"'
        run_lines = [
            f"    runpy.run_module({quoted_module}, run_name=\"__main__\", alter_sys=True)"
        ]
    else:
        module_name, attributes = entry.target.split(":", 1)
        run_lines = [
            f'    target = import_module("{module_name}")',
            f'    for attribute in "{attributes}".split("."):',
            "        target = getattr(target, attribute)",
            "    result = target()",
            "    if isinstance(result, int):",
            "        raise SystemExit(result)",
        ]

    return (
        '"""Visual Studio Python F5 startup adapter generated by CDL."""\n\n'
        "from __future__ import annotations\n\n"
        + "\n".join(imports)
        + "\n\n"
        + f"PROJECT_ROOT = Path(__file__).resolve().parents[{parent_index}]\n"
        + "SEARCH_ROOTS = (\n"
        + search_root_lines
        + "\n)\n\n"
        + "for search_root in reversed(SEARCH_ROOTS):\n"
        + "    if search_root.is_dir() and str(search_root) not in sys.path:\n"
        + "        sys.path.insert(0, str(search_root))\n\n"
        + f"os.chdir({working_expression})\n\n\n"
        + "def _run() -> None:\n"
        + "\n".join(run_lines)
        + "\n\n\n"
        + 'if __name__ == "__main__":\n'
        + "    _run()\n"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a Visual Studio Python F5 startup adapter."
    )
    parser.add_argument(
        "project_root",
        nargs="?",
        default=".",
        help="Python project root (defaults to current directory)",
    )
    entry = parser.add_mutually_exclusive_group()
    entry.add_argument(
        "--module",
        help="module runnable with python -m MODULE",
    )
    entry.add_argument(
        "--callable",
        help="console entry in MODULE:FUNCTION form",
    )
    parser.add_argument(
        "--output",
        default="study/cdl_startup.py",
        help="output path relative to the project root",
    )
    parser.add_argument(
        "--working-dir",
        default=".",
        help="working directory relative to the project root",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace a different existing startup file",
    )
    return parser.parse_args()


def main() -> int:
    arguments = parse_args()
    try:
        root = Path(arguments.project_root).expanduser().resolve()
        if not root.is_dir():
            raise RuntimeError(f"错误：项目目录不存在：{root}")

        if arguments.module:
            entry = module_entry(arguments.module, "--module")
        elif arguments.callable:
            entry = callable_entry(arguments.callable, "--callable")
        else:
            entry = detect_entry(root)

        output = output_path(root, arguments.output)
        working_dir = working_directory(root, arguments.working_dir)
        content = render_adapter(root, output, working_dir, entry)

        status = "created"
        if output.exists():
            existing = output.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
            if existing == content:
                status = "unchanged"
            elif not arguments.force:
                raise RuntimeError(
                    f"错误：启动文件已存在且内容不同：{output}。"
                    "请检查后显式传入 --force 才会覆盖。"
                )
            else:
                status = "updated"

        if status != "unchanged":
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(content, encoding="utf-8", newline="\n")

        print(f"status={status}")
        print(f"startup={output}")
        print(f"mode={entry.mode}")
        print(f"entry={entry.target}")
        print(f"entry_source={entry.source}")
        print(f"working_dir={working_dir}")
        return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
