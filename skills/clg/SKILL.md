---
name: clg
description: Instrument an AI project at its LLM call boundary to capture raw request and response logs, then render request logs as readable Markdown. Use when the user says "clg", "code llm logging", asks to add LLM input/output logging, integrate exchange logs, regenerate request Markdown, or validate LLM log files. Preserve raw payloads, stream behavior, and application failure semantics.
metadata:
  short-description: Capture LLM exchanges and render request Markdown
---

# CLG: Code LLM Logging

Add end-to-end logging for LLM input/output exchanges:

```text
AI application calls LLM
  -> capture raw request and response at the LLM boundary
  -> write 000001_req.txt and 000001_res.txt
  -> derive readable 000001_req.md
  -> return or stream the original response unchanged
```

This single skill covers both capture and Markdown rendering. Do not create a
separate rendering-only skill for the same pipeline.

## Output Contract

```text
<exchange-root>/<session>/
|-- 000001_req.txt   raw request, source of truth
|-- 000001_req.md    readable request view, rebuildable
|-- 000001_res.txt   raw response, source of truth
`-- 000002_req.txt
```

Rules:

- Do not modify raw request or response payloads for presentation.
- Do not generate `*_res.md`.
- Do not truncate messages or split body content into extra text files.
- Request Markdown is a derived view and may be regenerated at any time.
- Capture, raw-writing, and Markdown failures must not change LLM request
  arguments, returned objects, exceptions, or streamed chunks.

## Resolve the Task

Determine which mode the user needs:

1. **Capture/integrate** - add raw LLM I/O logging to an application.
2. **Render** - generate or refresh `*_req.md` from existing `*_req.txt`.
3. **Check** - verify naming, Markdown, raw preservation, and stream behavior.
4. **All** - integrate capture and rendering together.

Read only the supporting documents needed for the task:

- [references/INTEGRATION.md](references/INTEGRATION.md): logger API and project
  integration patterns.
- [references/DESIGN.md](references/DESIGN.md): invariants and failure isolation.
- [references/FORMAT.md](references/FORMAT.md): exact request Markdown format.
- [assets/examples/sample_req.txt](assets/examples/sample_req.txt) and
  [assets/examples/sample_req.md](assets/examples/sample_req.md): reference pair.

## Integrate Capture

1. Locate the lowest common LLM boundary in the project, such as the shared API
   client or model adapter. Avoid instrumenting individual feature handlers.
2. Choose a log root:
   - follow an existing project `llm_exchanges` convention;
   - otherwise use `<project-root>/llm_exchanges`;
   - allow an environment/config switch to disable capture.
3. Use or adapt the bundled logger:

   ```python
   from llm_exchange_logger import LLMExchangeLogger

   logger = LLMExchangeLogger(
       "llm_exchanges",
       model=payload["model"],
       stream=False,
   )
   response = logger.capture_call(
       lambda: client.chat.completions.create(**payload),
       payload,
   )
   ```

   For streaming, set `stream=True`; `capture_call()` returns a wrapper that
   yields each SDK chunk unchanged while writing raw JSON Lines to `res.txt`.

4. If the project already owns a logger, call the renderer only after the raw
   request file has been successfully written and closed. Keep raw logging
   independent from Markdown errors.
5. Never buffer an entire stream before yielding if the original API is
   incremental.

## Render Existing Logs

Use the bundled script from this skill's `scripts` directory:

```powershell
python scripts/render_existing_request.py path\to\000001_req.txt
python scripts/render_existing_request.py path\to\llm_exchanges
```

The script:

- reads the raw metadata and JSON request;
- writes the matching sibling `*_req.md`;
- never modifies `*_req.txt` or `*_res.txt`;
- never creates `*_res.md`.

## Verification

At minimum verify:

1. Matching IDs exist for `req.txt`, `req.md`, and `res.txt`.
2. The request Markdown contains the complete messages with real line breaks.
3. Embedded backticks do not break fenced blocks.
4. Stream chunks are yielded in the original order and unchanged.
5. A Markdown rendering error does not affect raw request/response logs.
6. A logger/file error does not fail or alter the LLM call.
7. A failing or cancelled stream keeps its original exception/cancellation while
   leaving a useful response status.

## Security and Scope

- Raw prompts, tool arguments, and model responses may contain secrets.
  Logging must be opt-in at the application configuration level.
- Redact sensitive data before passing it to the logger when the project
  requires it; do not assume Markdown rendering is a redaction boundary.
- Do not log credentials, authorization headers, or API keys.
- Do not change model parameters, retry behavior, tool execution, or response
  parsing as part of integration.
- Do not read or modify test files unless the user explicitly asks for test
  coverage or validation changes.
