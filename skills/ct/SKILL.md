---
name: ct
description: Translate suitable natural-language prose in TXT and Markdown files into Simplified Chinese while preserving code, technical identifiers, links, and document structure. Supports explicit file paths and confirmed wildcard batches, writing sibling files with a _cn suffix. Use when the user says "ct", "code translator", asks to translate a TXT/Markdown file, or requests translated LLM-exchange logs.
metadata:
  short-description: Translate readable text while preserving code
---

# CT: Code Translator

Translate the human-readable parts of an existing text file without rewriting its
code or structure.

## Translation Scope

Default to translating all suitable natural-language prose across the file,
including `system`, `user`, and `assistant` message content when those roles
exist.

- Role names are metadata, not translation boundaries.
- Do not translate only `system` by default.
- A user may narrow the scope with an explicit instruction such as:

  ```text
  $ct file.md role=system
  $ct file.md section=02
  $ct file.md only the assistant explanation
  ```

Selection is semantic and structure-aware rather than tied to one hard-coded
heading format. Known formats such as JSON messages and CLG request reports may
use structural evidence to improve reliability.

If the requested scope cannot be identified confidently, stop and ask instead
of guessing.

## Supported Inputs

Support:

- `.txt`
- `.md`

Reject binary files and unsupported formats. Preserve the original encoding and
line-ending style when practical, and default to UTF-8 for new output.

## Output Naming and Safety

Write beside the input by inserting `_cn` before the final extension:

```text
000001_req.txt -> 000001_req_cn.txt
README.md      -> README_cn.md
foo.bar.txt    -> foo.bar_cn.txt
```

- Never modify the input file.
- Do not overwrite an existing `_cn` file unless the user explicitly asks to
  replace it.
- Refuse an input whose stem already ends in `_cn`; never create `_cn_cn`.
- Validate the complete result before writing it.
- Report the output path after writing.

## Wildcard Confirmation Gate

When the input contains a wildcard, first expand the pattern without reading
from or writing to the matched files beyond preflight inspection. Exclude
`*_cn.*` outputs and process only matching files.

Before translating, reply with:

1. the exact number of matched files;
2. every input path, sorted by full path;
3. the corresponding `_cn` output path for every file;
4. any existing output conflicts;
5. any unsupported matches that will be ignored.

Example:

```text
匹配到 3 个待翻译文件：

1. C:\...\000001\aaa\foo.md -> C:\...\000001\aaa\foo_cn.md
2. C:\...\000001\bbb\bar.md -> C:\...\000001\bbb\bar_cn.md
3. C:\...\000001\ccc\baz.md -> C:\...\000001\ccc\baz_cn.md

确认后开始翻译。
```

Do not create, modify, or replace any file until the user explicitly confirms
the expanded list. A request that merely contains a wildcard is not
confirmation. If an output already exists, stop that batch unless the user
explicitly authorizes replacement.

## Text to Translate

Translate natural-language prose that helps a person understand the file,
including:

- explanations, instructions, questions, answers, and summaries;
- system/user/assistant message prose;
- ordinary Markdown paragraphs, list explanations, table prose, and readable
  prose headings;
- natural-language descriptions in structured log values when context makes
  them clearly human-readable.

Keep the original meaning, tone, conditions, negations, ordering, and strength
of requirements. Do not summarize, polish, omit, or add explanations.

Already-Chinese prose should remain unchanged.

## Protected Content

Do not translate or alter:

- fenced code blocks and the code inside them, including comments;
- inline code;
- commands, flags, environment variables, file paths, and filenames;
- identifiers such as function, method, class, module, package, table, and model
  names;
- product names, API names, and recognized technical terms;
- JSON/YAML keys, tool names, tool call arguments, schemas, status values, and
  role values;
- URLs, Markdown link targets, anchors, query strings, and HTML attributes;
- placeholders and template syntax such as `{name}`, `${VAR}`, `%s`, and `{{x}}`;
- stack traces, compiler output, protocol fields, and timestamps;
- Markdown heading markers, list markers, table delimiters, indentation, and
  other structural syntax.

When a technical term has no safe Chinese equivalent, keep the English term.
Preserve strong instructions such as `MUST` and `must not`; do not weaken them.

Code blocks inside translation text remain completely unchanged. If a code
comment needs translation, the user must request that separately.

## LLM Exchange Markdown

CLG-generated request reports use an outer `text` fence as a display wrapper.
For a recognized CLG message section:

1. treat the outer wrapper as structure;
2. inspect its contents as message prose plus any nested code blocks;
3. translate the natural-language prose outside nested code;
4. preserve nested code fences and inline code exactly.

Example:

````text
Ok, I will:                              -> translate

1. Switch the greeting text...          -> translate

show_greeting.py                         -> preserve
```python
print(f"Hey {name}")                     -> preserve
```
````

Do not translate the CLG document title, message overview, role labels such as
`02 user` or `03 assistant`, anchors, return-to-top links, raw payload links,
or status metadata.

Translation changes character counts. After translating a CLG message section,
recalculate that message's `chars` and `lines` statistics in both the overview
and section metadata. Recalculation is structural maintenance, not translation.

## LLM Exchange TXT

For a structured raw request/response log:

- identify the payload boundary before JSON parsing;
- select natural-language fields according to the user's requested scope;
- translate message `content` prose for all applicable roles;
- preserve role labels, JSON keys, tool calls, function arguments, model names,
  stream chunks, status fields, and payload ordering;
- preserve non-text and multimodal structure.

Do not translate an entire raw JSON document as one string.

## Workflow

1. Resolve the input file or wildcard and the user's requested scope.
2. For wildcards, perform the confirmation gate in full before translation.
3. Partition the input into:
   - translatable natural-language segments;
   - structural tokens;
   - protected code and technical segments.
4. Translate only the first category into Simplified Chinese.
5. Reassemble the file using every protected segment exactly as it appeared.
6. Verify:
   - input file is unchanged;
   - protected segments are byte-for-byte unchanged;
   - structure and ordering are preserved;
   - no content was truncated;
   - CLG-derived statistics are recalculated correctly;
   - only the intended scope changed.
7. Write the sibling `_cn` output and report success or failure.

## Ambiguity Rules

Stop without writing when:

- the user specifies a role or section that cannot be identified;
- a required structured payload cannot be parsed safely;
- code and prose boundaries are too ambiguous to protect reliably;
- the wildcard list has not been explicitly confirmed;
- an output conflict exists and overwrite permission was not given.

If a segment is still unclear after preflight, preserve it unchanged and report
it rather than risking translation of code or structure.
