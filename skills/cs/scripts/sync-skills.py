#!/usr/bin/env python3
"""Synchronize skills from this Skills repository into a target agent."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path


EXPECTED_REPOSITORY = "diaochunmeng002-crypto/skill"
IGNORED_DIRECTORIES = {"__pycache__", ".pytest_cache", ".mypy_cache"}
IGNORED_FILES = {".DS_Store", "Thumbs.db"}

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")


@dataclass(frozen=True)
class SkillPlan:
    name: str
    source: Path
    target: Path
    state: str
    source_digest: str
    target_digest: str | None
    changed_files: int
    target_only_files: int


def run_git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout.strip()


def normalize_remote(url: str) -> str:
    value = url.strip().rstrip("/")
    if value.endswith(".git"):
        value = value[:-4]
    if value.startswith("git@github.com:"):
        value = value.split(":", 1)[1]
    elif "github.com/" in value:
        value = value.split("github.com/", 1)[1]
    return value.lower()


def validate_skills_project() -> Path:
    cwd = Path.cwd().resolve()
    try:
        repo_root = Path(run_git(cwd, "rev-parse", "--show-toplevel")).resolve()
    except Exception as error:
        raise RuntimeError(
            "错误：CS 只能在 Skills 项目中使用，当前目录不是 Git 仓库。"
        ) from error

    if not (repo_root / "skills").is_dir() or not (repo_root / "AGENTS.md").is_file():
        raise RuntimeError(
            f"错误：CS 只能在 Skills 项目中使用；当前仓库结构不符合要求：{repo_root}"
        )

    try:
        remote = run_git(repo_root, "remote", "get-url", "origin")
    except Exception as error:
        raise RuntimeError(
            "错误：无法确认 Skills 项目身份；origin 远端缺失。"
        ) from error

    if normalize_remote(remote) != EXPECTED_REPOSITORY:
        raise RuntimeError(
            "错误：CS 只能用于 diaochunmeng002-crypto/Skill 这个 Skills 项目；"
            f"当前 origin 是 {remote}"
        )

    return repo_root


def detect_agent(explicit: str | None) -> str:
    if explicit:
        return explicit
    environment = os.environ
    if any(key.startswith("CURSOR_") for key in environment):
        return "cursor"
    if "CODEX_HOME" in environment or any(
        key.startswith("CODEX_") for key in environment
    ):
        return "codex"
    raise RuntimeError(
        "错误：无法判断当前 Agent。请显式指定 --agent cursor 或 --agent codex。"
    )


def target_root_for(
    repo_root: Path,
    agent: str,
    scope: str,
    explicit_target: Path | None,
) -> Path:
    if explicit_target is not None:
        return explicit_target.expanduser().resolve()

    home = Path.home()
    if agent == "cursor":
        root = repo_root / ".cursor" / "skills" if scope == "project" else home / ".cursor" / "skills"
    elif agent == "codex":
        if scope == "project":
            root = repo_root / ".agents" / "skills"
        else:
            codex_home = os.environ.get("CODEX_HOME")
            if codex_home:
                root = Path(codex_home).expanduser() / "skills"
            elif (home / ".codex" / "skills").exists():
                root = home / ".codex" / "skills"
            else:
                root = home / ".agents" / "skills"
    else:
        raise RuntimeError(f"错误：不支持的 Agent：{agent}")
    return root.resolve()


def ignored(relative_path: Path) -> bool:
    if any(part in IGNORED_DIRECTORIES for part in relative_path.parts):
        return True
    return relative_path.name in IGNORED_FILES or relative_path.suffix.lower() in {
        ".pyc",
        ".pyo",
    }


def snapshot(root: Path) -> dict[str, str]:
    if not root.is_dir():
        return {}
    result: dict[str, str] = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if ignored(relative):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        result[relative.as_posix()] = digest
    return result


def digest_mapping(mapping: dict[str, str]) -> str:
    payload = json.dumps(mapping, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def discover_source_skills(repo_root: Path) -> dict[str, Path]:
    skills_root = repo_root / "skills"
    result: dict[str, Path] = {}
    for directory in sorted(skills_root.iterdir(), key=lambda item: item.name.lower()):
        if (
            directory.is_dir()
            and not directory.name.startswith(".")
            and (directory / "SKILL.md").is_file()
        ):
            result[directory.name] = directory
    return result


def discover_target_skills(target_root: Path) -> set[str]:
    if not target_root.is_dir():
        return set()
    return {
        directory.name
        for directory in target_root.iterdir()
        if directory.is_dir()
        and not directory.name.startswith(".")
        and (directory / "SKILL.md").is_file()
    }


def plan_sync(
    repo_root: Path,
    agent: str,
    scope: str,
    target_root: Path,
    requested_skills: list[str],
) -> tuple[list[SkillPlan], str, list[str]]:
    sources = discover_source_skills(repo_root)
    names = requested_skills or sorted(sources)
    unknown = sorted(set(names) - set(sources))
    if unknown:
        raise RuntimeError(f"错误：Skills 项目中不存在：{', '.join(unknown)}")

    plans: list[SkillPlan] = []
    fingerprint_skills: list[dict] = []
    for name in sorted(dict.fromkeys(names)):
        source = sources[name]
        target = target_root / name
        source_files = snapshot(source)
        target_files = snapshot(target)

        if not target.exists():
            state = "install"
            target_digest = None
            changed_files = len(source_files)
            target_only_files = 0
        elif not target.is_dir():
            raise RuntimeError(f"错误：目标路径不是目录：{target}")
        elif source_files == target_files:
            state = "same"
            target_digest = digest_mapping(target_files)
            changed_files = 0
            target_only_files = 0
        else:
            state = "update"
            target_digest = digest_mapping(target_files)
            changed_files = sum(
                1
                for path, digest in source_files.items()
                if target_files.get(path) != digest
            )
            target_only_files = sum(
                1 for path in target_files if path not in source_files
            )

        plans.append(
            SkillPlan(
                name=name,
                source=source,
                target=target,
                state=state,
                source_digest=digest_mapping(source_files),
                target_digest=target_digest,
                changed_files=changed_files,
                target_only_files=target_only_files,
            )
        )
        fingerprint_skills.append(
            {
                "name": name,
                "source_digest": plans[-1].source_digest,
                "target_digest": target_digest,
                "state": state,
            }
        )

    orphan_skills = sorted(discover_target_skills(target_root) - set(sources))
    fingerprint_payload = {
        "agent": agent,
        "scope": scope,
        "target_root": str(target_root),
        "skills": fingerprint_skills,
    }
    fingerprint = hashlib.sha256(
        json.dumps(
            fingerprint_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return plans, fingerprint, orphan_skills


def print_plan(
    repo_root: Path,
    agent: str,
    scope: str,
    target_root: Path,
    plans: list[SkillPlan],
    fingerprint: str,
    orphan_skills: list[str],
    force: bool = False,
) -> None:
    if force:
        print("CS — 强制同步（预检后立即应用）")
    else:
        print("CS — 预检（尚未同步）")
    print(f"Skills 项目：{repo_root}")
    print(f"目标 Agent：{agent}（{scope}）")
    print(f"目标目录：{target_root}")
    print("版本来源：仅使用当前本地仓库，不执行 git pull/fetch")
    print(f"选择 skills：{len(plans)}")
    print()

    for state, title in (
        ("install", "将安装"),
        ("update", "将更新"),
        ("same", "已一致"),
    ):
        selected = [plan for plan in plans if plan.state == state]
        print(f"{title}（{len(selected)}）：")
        if not selected:
            print("  - 无")
        for plan in selected:
            if plan.state == "update":
                print(
                    f"  - {plan.name} "
                    f"(源文件变化 {plan.changed_files}，目标多余文件 {plan.target_only_files})"
                )
            else:
                print(f"  - {plan.name}")
        print()

    if orphan_skills:
        print("目标中存在但仓库中不存在的 skills（不会自动删除）：")
        for name in orphan_skills:
            print(f"  - {name}")
        print()

    print(f"Plan ID：{fingerprint}")
    if force:
        print("将立即执行同步；孤立 skills 仍只提示，不会自动删除。")
    else:
        print("当前未修改任何文件，尚未同步。明确确认后才会执行 --apply --plan-id。")


def copy_source(source: Path, destination: Path) -> None:
    def ignore(directory: str, names: list[str]) -> set[str]:
        ignored_names = set()
        for name in names:
            candidate = Path(name)
            if name in IGNORED_DIRECTORIES or name in IGNORED_FILES:
                ignored_names.add(name)
            elif candidate.suffix.lower() in {".pyc", ".pyo"}:
                ignored_names.add(name)
        return ignored_names

    shutil.copytree(source, destination, ignore=ignore)


def restore_inherited_permissions(stage_root: Path) -> None:
    if os.name != "nt":
        return
    result = subprocess.run(
        ["icacls", str(stage_root), "/reset", "/T", "/C"],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f"错误：无法恢复暂存目录的继承权限：{detail or stage_root}"
        )


def apply_plan(
    target_root: Path,
    plans: list[SkillPlan],
    fingerprint: str,
    expected_fingerprint: str,
) -> tuple[int, int, int]:
    if fingerprint != expected_fingerprint:
        raise RuntimeError(
            "错误：预检后源文件、目标目录或选择范围发生了变化。"
            "没有写入任何文件；请重新预检并确认。"
        )

    changed = [plan for plan in plans if plan.state != "same"]
    if not changed:
        return 0, 0, len(plans)

    target_root.mkdir(parents=True, exist_ok=True)
    installed = 0
    updated = 0

    for plan in changed:
        stage_root = target_root / f".{plan.name}.cs-stage-{uuid.uuid4().hex}"
        stage_root.mkdir()
        stage_skill = stage_root / plan.name
        backup = target_root.parent / f".{plan.name}.cs-backup-{uuid.uuid4().hex}"
        moved_existing = False
        try:
            copy_source(plan.source, stage_skill)
            restore_inherited_permissions(stage_root)
            if digest_mapping(snapshot(stage_skill)) != plan.source_digest:
                raise RuntimeError(f"错误：暂存副本校验失败：{plan.name}")

            if plan.state == "install":
                if plan.target.exists():
                    raise RuntimeError(f"错误：目标在预检后出现：{plan.target}")
                stage_skill.replace(plan.target)
                installed += 1
            else:
                plan.target.replace(backup)
                moved_existing = True
                try:
                    stage_skill.replace(plan.target)
                except Exception:
                    backup.replace(plan.target)
                    moved_existing = False
                    raise
                shutil.rmtree(backup)
                moved_existing = False
                updated += 1
        finally:
            if moved_existing and backup.exists() and not plan.target.exists():
                backup.replace(plan.target)
            shutil.rmtree(stage_root, ignore_errors=True)

    same = len(plans) - installed - updated
    return installed, updated, same


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync skills from this Skills repository to an agent."
    )
    parser.add_argument("--agent", choices=("codex", "cursor"))
    parser.add_argument("--scope", choices=("user", "project"), default="user")
    parser.add_argument(
        "--target-root",
        type=Path,
        help="explicit target skills directory (primarily for agent adapters/tests)",
    )
    parser.add_argument(
        "--skill",
        action="append",
        default=[],
        help="skill name to sync; repeat for multiple skills; omit for all",
    )
    execution = parser.add_mutually_exclusive_group()
    execution.add_argument("--apply", action="store_true")
    execution.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="print the plan and apply it immediately without a second confirmation",
    )
    parser.add_argument("--plan-id")
    return parser.parse_args()


def main() -> int:
    arguments = parse_args()
    try:
        repo_root = validate_skills_project()
        agent = detect_agent(arguments.agent)
        target_root = target_root_for(
            repo_root,
            agent,
            arguments.scope,
            arguments.target_root,
        )
        plans, fingerprint, orphan_skills = plan_sync(
            repo_root,
            agent,
            arguments.scope,
            target_root,
            arguments.skill,
        )

        if arguments.force:
            if arguments.plan_id:
                raise RuntimeError("错误：--force 不能与 --plan-id 同时使用。")
            print_plan(
                repo_root,
                agent,
                arguments.scope,
                target_root,
                plans,
                fingerprint,
                orphan_skills,
                force=True,
            )
            sys.stdout.flush()
            installed, updated, same = apply_plan(
                target_root,
                plans,
                fingerprint,
                fingerprint,
            )
            print(f"同步完成：安装 {installed}，更新 {updated}，已一致 {same}。")
            return 0

        if arguments.apply:
            if not arguments.plan_id:
                raise RuntimeError(
                    "错误：--apply 必须同时提供预检生成的 --plan-id。"
                )
            installed, updated, same = apply_plan(
                target_root,
                plans,
                fingerprint,
                arguments.plan_id,
            )
            print(f"同步完成：安装 {installed}，更新 {updated}，已一致 {same}。")
            return 0

        print_plan(
            repo_root,
            agent,
            arguments.scope,
            target_root,
            plans,
            fingerprint,
            orphan_skills,
        )
        return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
