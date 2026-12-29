---
name: ca
description: Static comprehensive code analysis from the main entry point. One ca invocation performs one shared analysis and generates a key-node reading map, a detailed static call stack, and a coarse-grained Mermaid structure and sequence diagram as timestamped files in study/. Use for ca, code analyze, code maps, call stacks, architecture diagrams, or legacy ce requests. Do not modify product code.
metadata:
  short-description: Generate code map, call stack, and diagrams
---

# CA: Code Analyze

## Invocation

Use the skill with the single invocation:

```text
ca
```

Do not require formal subcommands such as `ca map`, `ca callstack`, or
`ca diagram`. Those concepts are internal report sections, not user-facing mode
switches.

Every ordinary `ca` performs one shared analysis and writes all three files
with the same local timestamp:

```text
study/ca_map_<stamp>.txt
study/ca_callstack_<stamp>.txt
study/ca_diagram_<stamp>.md
```

If the user explicitly asks in natural language for only one artifact, such as
"只要调用栈" or "只画结构图", honor that narrow request. This is a per-request
scope restriction, not a required command syntax.

Legacy `ce` or Code Entry requests are treated as ordinary `ca` requests.
These are static analyses; CA does not edit product code.

## Shared Analysis

1. Identify the workspace root and likely canonical entry:
   - prefer explicit user input;
   - inspect manifests, console scripts, `__main__.py`, common entry files, and
     README run commands;
   - do not read or edit files whose name or path contains `test` unless the
     user directly asks.

2. Build one shared evidence set before writing reports:
   - coarse components and dependency edges;
   - 8-15 key nodes that unlock broad areas of the repository;
   - the ordered static call flow from the canonical entry;
   - state transitions, important loops, branches, and external boundaries.

3. Reuse that evidence for every output:
   - map nodes should agree with diagram components;
   - diagram edges should not contradict the call stack;
   - sequence participants should come from the same components and main flow;
   - mark dynamic, reflected, plugin, async, or thread-dependent behavior as
     inferred rather than source-confirmed.

4. Write all three files under `<workspace>/study/` using the same stamp:
   - create `study/` when absent;
   - use local time in `yyyyMMdd_HHmmss`;
   - do not overwrite existing reports;
   - honor an explicit alternative output directory from the user.

5. Report the three generated paths and any unavailable or inferred diagrams.

## Reading Map Report

1. Find the project type and entry hints using minimal reads:
   - prefer explicit user context;
   - inspect README run commands, build manifests, solution/project files, and
     typical entry files;
   - do not read or edit files whose name or path contains `test` unless the
     user directly asks.

2. Identify breadth-first key-node categories:
   - entry and bootstrapping;
   - configuration and environment overlays;
   - dependency injection and service registration;
   - routes, endpoints, commands, RPC handlers, and message consumers;
   - core domain orchestration and main workflow;
   - data access, external integrations, resilience, observability, and security.

3. Choose **8-15** high-value nodes:
   - one file or function should unlock a whole area;
   - prefer the default runtime wiring over inactive alternates;
   - each node gets one short explanation and one exact source link;
   - do not expand full call order. This mode is a reading map, not a call stack.

4. Write to:

   ```text
   study/ca_map_<stamp>.txt
   ```

5. Use this report structure:

   ```text
   CA MAP 关键结点分析：<project name>
   生成时间：<yyyy-MM-dd HH:mm:ss timezone>
   工作区：<workspace root>
   基线提交：<git commit subject, or "not a git repository">
   分析范围：<default runtime path and exclusions>

   == 关键结点清单（key nodes） ==

   1) [Node name] — 一句话说明
      - Link: <relative/source/path:line or clickable link>

   ...
   备注
   - 这是广度优先的阅读地图，不展开完整调用栈。
   - 动态注册、插件或反射行为需结合运行日志或断点确认。
   ```

Map scope:

- 精简/只要入口到核心：5-7 nodes.
- 默认：8-15 nodes.
- 全量/覆盖所有模块：15-30 nodes grouped by module, still no full call stack.

Map link order:

1. `relative/path:lineStart-lineEnd` when exact lines are known;
2. `relative/path` when lines are uncertain;
3. a URL when the node is defined by external config or documentation.

## Static Call Stack Report

1. Identify the workspace root and likely entry point:
   - Prefer explicit user input if provided.
   - Otherwise inspect common entry files such as `Program.cs`, `Main`, `__main__.py`, `cli.py`, `main.py`, `app.py`, package scripts, project files, or README run commands.
   - Do not read or edit files whose name or path contains `test` unless the user directly asks.

2. Trace the static call flow from the entry point:
   - Follow direct calls first.
   - Include important framework registration calls, graph/build pipeline calls, dependency setup, tool registration, router/edge registration, and runtime invocation calls.
   - For dynamic framework behavior, distinguish source-confirmed calls from inferred runtime behavior.
   - Default output scope: fully expand the repository's own code along the mainline path.
     - Main entry: the default CLI/program entry that most users run.
     - Mainline path: the path that reaches the core runtime loop (e.g., agent build -> run -> model/tool loop), excluding optional branches unless requested.
     - Third-party libraries stay folded to key API call points only (see "Scope Control").

3. Merge and optimize the call stack:
   - Group repeated parent call sites under one parent function.
   - Do not keep noisy repeated lines like `cli.main : 84`, `cli.main : 85`, `cli.main : 94` if the useful information is the child action.
   - Keep meaningful child actions like `load_dotenv`, `build_parser`, `from_env`, `bind_tools`, `add_node`, `add_conditional_edges`, `invoke`, `llm_call`, and router functions.
   - Use indentation to represent call depth.
   - Prefer putting each explanation on the same line as its call:
     `[call]  # explanation`.
   - Align `#` within a contiguous sibling group at a common display column.
     Use at least two spaces before `#`; prefer the next multiple-of-four tab
     stop after the normal call width.
   - Count CJK characters as two display columns. Do not let one exceptionally
     wide call shift the alignment column for the whole group.
   - Target a maximum report width of about 100 display columns. When a call is
     too wide, or the aligned explanation would exceed that width, put the
     explanation on the next line with two extra spaces and a `#` prefix.
   - Keep one explanation per call. If it does not fit comfortably beside the
     call, shorten it instead of creating a long right-hand column.
   - Omit obvious telemetry/logging-only lines by default:
     - Examples: `active_logger.log(...)`, `logger.log(...)`, metric counters, tracing spans.
     - Replace with a single collapsed note only when it helps: `logging (omitted)`.
     - Include these lines only if the user explicitly asks: "包含日志/不要忽略 log/保留 telemetry".

4. Add state/data-flow notes where useful:
   - Show where key state fields are created, formatted, passed, mutated, or consumed.
   - For agent/LLM systems, explicitly identify prompt construction, model invocation, tool execution, retry, guardrail, routing, and termination points.
   - Apply the same inline-comment rule to state variables, flow arrows, config
     keys, and other report items. Do not revert to block-style comments just
     because the item name is short.
   - In a `[关键状态流]` or similar section, align `#` within that group even
     when the preceding items use `->` instead of a stack-style node.

5. Write the final output file:
   - Use `<workspace>/study/`.
   - Create `study/` when it does not exist.
   - Filename format must be `ca_callstack_<stamp>.txt`, using the same
     timestamp as the map and diagram files.
   - Include a final note section explaining what the static analysis can prove and what requires runtime trace/debugger evidence.

## Static Call Stack Format

Use this structure:

```text
[entry point]                    # 程序入口 / main entry
[parent function]                # 阶段说明
  [important child call]         # 说明这个调用做什么
  [another child call]           # 说明这个调用做什么
  [a child call that is too wide to annotate inline]
    # 宽行回退：说明放在下一行，避免右侧注释被推到很远。

[关键状态流]
  abs_fnames                    # 可编辑文件；进入 chat_files 和 repo map。
  abs_read_only_fnames          # 只读文件；进入 readonly_files。
  cur_messages                  # 当前轮消息；发送前后分别追加 user/assistant。
  done_messages                 # 历史消息；经 ChatSummary 压缩。
  ChatChunks                    # 顺序：system、examples、files、done、reminder。
  partial_response_content      # 当前模型回复；流式与非流式最终都写入这里。

总备注：这份静态调用链能证明什么，不能证明什么
能证明：
  - ...
不能证明：
  - ...
```

## Call Stack Scope

Default behavior (完全展开):
- Expand the repository's own code along the main entry -> mainline path.
- Keep third-party libraries folded to key API call points only (no internal frames/line numbers).
- Still omit optional branches/alternate entry points unless the user asks for them.

If the user asks for "精简/主线路径/摘要/只要主入口主线路径":
- Collapse details to a minimal mainline summary (only the key calls needed to explain plan/prompt/model/tool/routing/termination).

If the user asks for "全量/详细/包含分支/包含备用入口/包含所有 flags/包含所有 provider/tools":
- Expand to include alternate entry points, optional modes, and the branch structure.
- Include provider/tool registration details and per-domain plan steps if relevant.

If the user asks for "完全展开":
- Expand all code paths for the repository's own code under the mainline path.
- Keep third-party libraries folded to key API call points only (do not expand their internal call stacks):
  - `langgraph`: `StateGraph(...)`, `add_node/add_edge/add_conditional_edges`, `compile`, `ToolNode(...)`, `app.invoke(...)`
  - `langchain/openai`: `ChatOpenAI(...)`, `bind_tools(...)`, `model.invoke(...)`
- When a third-party call is important, include it as a single leaf line with a short note, but do not enumerate internal frames/line numbers.

## Diagram Report

Write `<workspace>/study/ca_diagram_<stamp>.md` from the same shared analysis.
It contains both coarse diagrams:

````markdown
# CA DIAGRAM <stamp>

生成时间：<yyyy-MM-dd HH:mm:ss timezone>
工作区：<workspace root>
基线提交：<git commit or "not a git repository">

## 结构图

```mermaid
flowchart LR
    CLI["CLI"] -->|构造| CORE["Core"]
    CORE -->|调用| LLM["LLM"]
    CORE -->|调度| TOOLS["Tools"]
    TOOLS -->|读写| REPO["Repository"]
```

## 时序图

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant CLI
    participant CORE as Core
    participant LLM
    participant TOOLS as Tools

    U->>CLI: 输入请求
    CLI->>CORE: 构造运行上下文
    loop Agent 循环
        CORE->>LLM: 请求模型
        LLM-->>CORE: 返回工具调用
        CORE->>TOOLS: 执行工具
        TOOLS-->>CORE: 返回结果
    end
```

## 备注
- 本图由静态源码推导，不等同于运行时 trace。
````

Diagram constraints:

- The diagram is coarse-grained and uses the same components and main flow as
  the map and call stack. Do not independently rescan the project.
- Structure diagram: normally 5-12 components and no more than about 20 edges.
  Label important edge actions, and fold third-party libraries to integration
  boundaries.
- Sequence diagram: normally 5-8 participants. Show the representative main
  path, important loop, and critical success/failure branch instead of every
  helper call.
- Do not expand every class or function.
- Async ordering, threads, callbacks, reflection, plugins, and dynamic dispatch
  are static inference; mark uncertain ordering explicitly.
- If one diagram cannot be derived confidently, still create the report with a
  short "未确认" note instead of inventing edges or timing.

## Style Rules

- Prefer Chinese explanations if the user is using Chinese.
- Keep report items and call lines compact.
- Prefer inline `#` explanations over block-style comments.
- Apply inline alignment to every block type: calls, state variables, flow
  arrows, configuration entries, and summary items.
- Align comments in nearby sibling lines within the same section and indentation
  level, but do not chase alignment across unrelated sections or branches.
- Cap alignment columns around 48 display columns. Long calls use the next-line
  fallback instead of pushing all comments to the right.
- Keep descriptions short. If an inline description would make the line awkward,
  put it on the following line rather than shrinking the gap or wrapping the
  call line.
- Avoid a raw debugger-style dump unless the user explicitly asks for it.
- If runtime behavior is inferred from framework conventions, label it as inferred.
- If exact runtime line numbers from third-party libraries are needed, ask the user for a runtime call stack, trace, or debugger capture.
