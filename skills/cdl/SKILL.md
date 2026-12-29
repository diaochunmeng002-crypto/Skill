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

3. Run the mandatory **Environment Readiness Gate** before generating the
   report:
   - Identify the interpreter Visual Studio will actually run. Prefer an
     existing project-local environment such as `.venv/Scripts/python.exe` on
     Windows or `.venv/bin/python` on POSIX. A `python` found on `PATH` is only
     provisional evidence; the Visual Studio-selected interpreter is
     authoritative.
   - Run the bundled checker with the target interpreter:

     ```text
     python scripts/check_vs_python_env.py <project-root>
     python scripts/check_vs_python_env.py <project-root> --python <interpreter> --extra dev
     ```

   - If runtime dependencies are missing and the project already has a
     `.venv`, install the project only into that environment:

     ```text
     <project>/.venv/Scripts/python.exe -m pip install -e <project>
     ```

     Use `.venv/bin/python` instead on POSIX. If no project environment exists,
     create `.venv` first, install `-e <project>` into it, and instruct the user
     to select that interpreter in Visual Studio.
   - Do not silently install a project into a shared/global Python that already
     serves other projects. Package resolver upgrades can break pinned tools.
     Modify a shared interpreter only when the user explicitly chooses it and
     accepts the dependency impact.
   - Re-run the checker after installation. In a real console, also run the
     generated adapter with `--help` using the target interpreter when the
     entry supports it; a non-console runner may be unsuitable for TUI packages
     such as `prompt_toolkit`.
   - Report F5 as ready only when the checker passes for the interpreter
     selected in Visual Studio and the console smoke check succeeds. Otherwise
     say `启动文件已生成，运行环境尚未就绪`, name the exact interpreter and
     missing dependencies, and give the next command. Creating `.venv` is not
     enough: the user must select its interpreter in Visual Studio.

4. Generate a startup adapter from this skill's directory when the canonical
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

5. Explain how to make Visual Studio run the file:
   - Install the **Python development** workload and open the solution or folder.
   - Select the project's active Python environment or virtual environment and
     install its dependencies. When a project `.venv` is used, explicitly
     verify that Visual Studio's active environment points to its interpreter;
     opening the folder alone does not switch away from a previously selected
     global interpreter.
   - For a `.pyproj` project, the startup file must belong to the project. If it
     is not visible in Solution Explorer, add the generated file as an existing
     item. Do not rewrite `.pyproj` automatically unless the user asks.
   - Right-click the startup file in Solution Explorer and select
     **Set as Startup Item**. For older wording, use **Set as Startup File**.
   - Press F5. Visual Studio uses the active project environment plus the
     project's Script Arguments, Search Paths, and Environment Variables.
   - Do not configure `debugpy.listen`, `ptvsd`, or an attach wait for normal
     F5. Those belong to a different workflow.

6. Account for environment and arguments:
   - Do not hardcode interpreter paths or virtual-environment paths in the
     startup adapter.
   - Command-line arguments are supplied by Visual Studio Project Properties
     and are preserved in `sys.argv`.
   - Visual Studio does not automatically treat a `.env` file as startup
     configuration. Use the project's documented loader or configure Debug
     Environment Variables if the application requires them.

7. Write a concise setup report:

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
- 目标解释器：<path>
- 环境检查：<environment_ready=True/False；缺失依赖或未验证原因>

[在 Visual Studio 2022/2026 中启动]
1. 打开包含 `.pyproj` 的解决方案，或使用 Open Folder 打开项目根目录。
2. 选择环境检查通过的项目 Python 环境；使用项目 `.venv` 时必须确认活动环境确实指向该解释器。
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
- Do not claim the environment is ready from `py_compile` alone. Check package
  metadata in the target interpreter and distinguish "adapter generated" from
  "F5 environment verified".
- Do not make the adapter re-exec a different interpreter to hide a Visual
  Studio environment mismatch; that would change debugging behavior and
  detach the debugger.
