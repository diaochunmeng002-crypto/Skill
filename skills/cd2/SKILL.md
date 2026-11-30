---
name: cd2
description: Generate or update VS Code or Cursor debugpy launch configurations for Python projects so F5 starts the correct module entry instead of a bare __main__.py script. Use when the user says "cd2", "code debug launch", "launch.json", or asks for F5 debugging. Pair with cd when both attach and F5 workflows are needed. Do not insert debug waits or debugpy listeners into product code unless explicitly requested.
metadata:
  short-description: Configure F5 debugpy launches for Python
---

# CD2: Code Debug Launch

Create or update the IDE launch configuration and a short startup guide for
debugging a Python project from VS Code or Cursor with F5.

## Relationship to CD

| Skill | Main mechanism | Typical environment | Product-code change |
|---|---|---|---|
| `cd` | Start in terminal, then attach | Any debugger with attach support | Add `--debugwait` |
| `cd2` | `debugpy` plus `launch.json` | VS Code / Cursor F5 | Usually only `.vscode`; optional `__main__.py` guard |

Do not use a `program` entry pointing at `./__main__.py` when an importable
package module exists.

## Workflow

1. Resolve the effective Python module entry:
   - inspect `[project.scripts]`, `[tool.poetry.scripts]`, package entry points,
     README commands, and `__main__.py`;
   - prefer the module users run with `python -m <package>`;
   - if `cd` is installed and the entry remains unclear, use:

     ```text
     python <cd-skill-dir>/scripts/scan_python_entries.py <project-root>
     ```

2. Build debugpy configurations:
   - `type`: `debugpy`
   - `request`: `launch`
   - `module`: the importable package/module name, not a filesystem path
   - `cwd`: `${workspaceFolder}`
   - `console`: `integratedTerminal`
   - `justMyCode`: `false`
   - `args`: only documented launch arguments
   - Python 3.13+: add `PYTHON_FROZEN_MODULES=off`
   - when a root `.env` controls startup, reference it through `envFile`

3. Keep the default configuration minimal. Add a second named configuration
   only when a documented CLI variant is materially useful, such as verbose
   output, a selected config file, or a service mode.

4. Merge into `.vscode/launch.json`:
   - preserve the existing version, unrelated configurations, JSONC comments,
     and formatting conventions where practical;
   - update a configuration with the same name instead of duplicating it;
   - do not replace unrelated launch entries.

5. Write a concise startup report:

   ```text
   <workspace>/study/cd2_yyyyMMdd_HHmmss.txt
   ```

6. Tell the user how to start the debugger both in the report and in the chat.

## launch.json Template

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Python: <project>",
      "type": "debugpy",
      "request": "launch",
      "module": "<importable-module>",
      "cwd": "${workspaceFolder}",
      "console": "integratedTerminal",
      "justMyCode": false,
      "args": []
    }
  ]
}
```

Conditional fields:

- Add `"env": { "PYTHON_FROZEN_MODULES": "off" }` for Python 3.13+.
- Add `"envFile": "${workspaceFolder}/.env"` only when that file exists and is
  part of the documented startup.
- Add `"args": ["--flag"]` only for documented arguments.

## Optional `__main__.py` Guard

Modify `package/__main__.py` only when the user also wants debugging the current
file directly. The guard must:

- preserve normal `python -m package` behavior;
- allow direct-file debugging by fixing `sys.path` or using a guarded absolute
  import;
- avoid changing import order outside the direct-file branch.

Do not add `sleep`, `debugpy.listen`, or debugger-control calls to product code
unless the user explicitly requests it.

## Report Template

```text
<Project> IDE 调试启动 (CD2)
工作目录：<workspace root>
调试入口：<module>（依据：<manifest/source path>）

[已写入]
文件：.vscode/launch.json
配置：<configuration name 1>
配置：<configuration name 2>（可选）

[怎么启动]
1. 用 VS Code 或 Cursor 打开包含 `.vscode` 的仓库根目录。
2. 激活项目虚拟环境；首次使用且需要 editable 安装时执行 `pip install -e .`。
3. 打开左侧“运行和调试”，选择指定 configuration。
4. 按 F5。
5. 确认 Python 扩展已安装并能识别 debugpy。

[不要做]
- 已有 `module` 配置时，不要把 F5 改成直接运行 `package/__main__.py`。
- 不要用“附加到进程”替代 F5；那是 `cd` 的流程。

[与 cd 配合]
- 正常 F5：直接使用本 skill 生成的 launch configuration。
- 需要 attach：先由 `cd` 增加 `--debugwait`，再从终端启动。

[备注]
- <only a critical caveat>
```

Omit empty sections and unused configurations.

## Scope Rules

- Do not remove or replace a `--debugwait` option already added by `cd`.
- Do not modify tests unless the user explicitly requests test debugging.
- Do not commit secret values; reference an existing env file when appropriate.
- Prefer `module` launches for package entries. Use `program` only for a
  single-file script with no importable package entry.
- Keep configuration names stable and descriptive.
- Do not claim F5 works until the module name and entry source have been checked.
