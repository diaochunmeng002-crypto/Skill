#!/usr/bin/env python3
"""Check whether a target Python interpreter has a project's runtime dependencies."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def project_python(root: Path) -> Path | None:
    candidates = (
        root / ".venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python",
    )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def resolve_python(root: Path, value: str | None) -> Path:
    if value is None:
        return (project_python(root) or Path(sys.executable)).resolve()
    candidate = Path(value).expanduser()
    if not candidate.is_absolute() and (root / candidate).exists():
        candidate = root / candidate
    if candidate.exists():
        return candidate.resolve()
    located = shutil.which(value)
    if located:
        return Path(located).resolve()
    raise RuntimeError(f"Python interpreter not found: {value}")


def load_requirements(root: Path, extras: list[str]) -> list[str]:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return []
    try:
        import tomllib
    except ModuleNotFoundError as error:
        raise RuntimeError("Python 3.11+ is required to inspect pyproject.toml") from error
    project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
    requirements = list(project.get("dependencies", []))
    optional = project.get("optional-dependencies", {})
    for extra in extras:
        if extra not in optional:
            raise RuntimeError(f"Unknown optional dependency group: {extra}")
        requirements.extend(optional[extra])
    names = []
    for requirement in requirements:
        match = REQUIREMENT_NAME.match(str(requirement))
        if match:
            names.append(match.group(1))
    return sorted(set(names), key=str.lower)


def inspect_target(python: Path, requirements: list[str]) -> dict:
    code = """
import importlib.metadata
import json
import sys
names = sys.argv[1:]
versions = {}
for name in names:
    try:
        versions[name] = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        versions[name] = None
print(json.dumps({
    "executable": sys.executable,
    "version": list(sys.version_info[:3]),
    "packages": versions,
}, ensure_ascii=False))
"""
    completed = subprocess.run(
        [str(python), "-c", code, *requirements],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"Unable to inspect {python}: {detail}")
    return json.loads(completed.stdout)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check the Python environment that Visual Studio will use for F5."
    )
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument(
        "--python",
        help="Target interpreter; defaults to <project>/.venv when present, otherwise the current interpreter",
    )
    parser.add_argument(
        "--extra",
        action="append",
        default=[],
        help="Optional pyproject dependency group to require; may be repeated",
    )
    return parser.parse_args()


def main() -> int:
    arguments = parse_args()
    try:
        root = Path(arguments.project_root).expanduser().resolve()
        if not root.is_dir():
            raise RuntimeError(f"Project directory not found: {root}")
        venv_python = project_python(root)
        python = resolve_python(root, arguments.python)
        requirements = load_requirements(root, arguments.extra)
        details = inspect_target(python, requirements)
    except Exception as error:
        print(f"error={error}")
        return 1

    missing = [name for name, version in details["packages"].items() if version is None]
    version_ready = tuple(details["version"][:2]) >= (3, 10)
    uses_project_venv = venv_python is not None and python == venv_python.resolve()
    ready = version_ready and not missing
    print(f"project_root={root}")
    print(f"project_venv={venv_python or 'not-found'}")
    print(f"target_python={python}")
    print(f"target_executable={details['executable']}")
    print(f"python_version={'.'.join(str(part) for part in details['version'])}")
    print(f"uses_project_venv={uses_project_venv}")
    print(f"runtime_dependencies={len(requirements)}")
    print(f"missing={', '.join(missing) if missing else 'none'}")
    print(f"environment_ready={ready}")
    if not ready:
        print("next=Install this project into the project-local .venv, select that interpreter in Visual Studio, and rerun this check.")
    return 0 if ready else 2


if __name__ == "__main__":
    raise SystemExit(main())
