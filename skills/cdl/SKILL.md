---
name: cdl
description: Generate a Visual Studio 2022 or 2026 Python F5 startup adapter for projects whose runnable entry is a package module or console script. Use when the user says "cdl", "code debug launch", "Visual Studio", "VS 2022", "VS 2026", "startup.py", "Set as Startup Item", or asks for traditional Visual Studio F5 debugging. Pair with cd for attach workflows. Do not generate VS Code or Cursor launch.json files or insert debugger control code into product code.
metadata:
  short-description: Generate Visual Studio Python F5 startup adapters
---

# CDL: Code Debug Launch

Prepare a Python project so traditional Visual Studio 2022 or Visual Studio 2026
can run its real application entry with F5. Use Visual Studio's native startup
file mechanism instead of VS Code launch configurations.

## Relationship to CD

| Skill | Main mechanism | Typical environment | Product-code change |
|---|---|---|---|
| `cd` | Start in terminal, then attach | Any debugger with attach support | Add `--debugwait` |
| `cdl` | Native Startup Item plus optional startup adapter | Visual Studio 2022 / 2026 F5 | Only a generated `study/cdl_startup.py` when needed |

Visual Studio 2022 and 2026 use the same startup-file model. Do not generate
separate adapters for different Visual Studio versions.

## Workflow

1. Identify the project root and Visual Studio integration mode:
   - a Python project (`.pyproj`) inside a solution;
   - or a folder opened directly in Visual Studio with **Open Folder**.
   - Do not inspect or modify `.vscode/launch.json`.

2. Resolve the canonical runnable entry:
   - Prefer `[project.scripts]`, `[tool.poetry.scripts]`, documented
     `python -m <package>` commands, package `__main__.py`, and README commands.
   - If an existing single-file entry such as `main.py` or `app.py` is already
     the canonical way to run the application, use that file directly as the
     Visual Studio Startup Item. Do not add an unnecessary wrapper.
   - If `cd` is installed and the entry remains unclear, use:

     ```text
     python <cd-skill-dir>/scripts/scan_python_entries.py <project-root>
     ```

3. Generate a startup adapter from this skill's directory when the canonical
   entry is a package module or console script:

   ```text
   python scripts/generate_vs_startup.py <project-root>
   python scripts/generate_vs_startup.py <project-root> --module <package>
   python scripts/generate_vs_startup.py <project-root> --callable <module>:<function>
   ```

   - Default output: `<project-root>/study/cdl_startup.py`.
   - Use `--working-dir <relative-path>` only when the documented application
     working directory is below the project root.
   - The generator auto-detects a single `pyproject.toml` console script or a
     single top-level/`src` package with `__main__.py`. Pass `--module` or
     `--callable` when multiple entries exist or the entry is documented only
     in README/source.
   - The generator refuses to overwrite a different existing startup file.
     Inspect it first; use `--force` only when the user explicitly wants it
     replaced.

4. Explain how to make Visual Studio run the file:
   - Install the **Python development** workload and open the solution or folder.
   - Select the project's active Python environment or virtual environment and
     install its dependencies.
   - For a `.pyproj` project, the startup file must belong to the project. If it
     is not visible in Solution Explorer, add the generated file as an existing
     item. Do not rewrite `.pyproj` automatically unless the user asks.
   - Right-click the startup file in Solution Explorer and select
     **Set as Startup Item**. For older wording, use **Set as Startup File**.
   - Press F5. Visual Studio uses the active project environment plus the
     project's Script Arguments, Search Paths, and Environment Variables.
   - Do not configure `debugpy.listen`, `ptvsd`, or an attach wait for normal
     F5. Those belong to a different workflow.

5. Account for environment and arguments:
   - Do not hardcode interpreter paths or virtual-environment paths in the
     startup adapter.
   - Command-line arguments are supplied by Visual Studio Project Properties
     and are preserved in `sys.argv`.
   - Visual Studio does not automatically treat a `.env` file as startup
     configuration. Use the project's documented loader or configure Debug
     Environment Variables if the application requires them.

6. Write a concise setup report:

   ```text
   <workspace>/study/cdl_yyyyMMdd_HHmmss.txt
   ```

## Generated Adapter

The generator writes a small, readable Python file. For a module entry it:

- adds the project root and `src/` (when present) to `sys.path`;
- changes the working directory to the selected project directory;
- runs `runpy.run_module("<module>", run_name="__main__", alter_sys=True)`.

For a console script such as `pkg.cli:main` it:

- adds the same project search roots;
- changes to the selected working directory;
- imports the target, calls it with no explicit arguments, and propagates an
  integer return value through `SystemExit`.

The generated file is a persistent F5 adapter, not a disposable report. Keep it
while the project uses this Visual Studio startup configuration.

## Report Template

```text
<Project> Visual Studio Python F5 (CDL)
项目根目录：<workspace root>
入口：<module or module:function>（依据：<manifest/source path>）
启动文件：<study/cdl_startup.py or existing direct entry>
工作目录：<working directory>

[已生成/已核对]
- 启动文件：<path>
- 入口类型：<module / callable / direct script>

[在 Visual Studio 2022/2026 中启动]
1. 打开包含 `.pyproj` 的解决方案，或使用 Open Folder 打开项目根目录。
2. 选择项目使用的 Python 环境并安装依赖。
3. 如果使用 `.pyproj`，确认启动文件已加入项目。
4. 在 Solution Explorer 中右键启动文件，选择 Set as Startup Item。
5. 按 F5。

[不要做]
- 不要生成或修改 `.vscode/launch.json`。
- 不要把 `debugpy.listen`、`ptvsd` 或调试等待写入业务代码。
- 不要在存在直接入口脚本时额外制造无意义的启动包装。

[与 cd 配合]
- 正常 F5：使用本 skill 生成的启动文件。
- 需要 attach：先由 `cd` 增加 `--debugwait`，再从终端启动。
```

Omit sections that do not apply.

## Scope Rules

- Do not generate VS Code or Cursor `launch.json` configurations.
- Do not claim F5 works until the entry, working directory, and active Python
  environment have been checked.
- Do not remove or replace a `--debugwait` option already added by `cd`.
- Do not modify tests unless the user explicitly requests test debugging.
- Do not commit secret values or embed environment secrets in the adapter.
- Prefer a direct existing entry file when it is already canonical; generate
  `study/cdl_startup.py` only when a wrapper adds real value.
- Keep the generated adapter minimal and idempotent.
