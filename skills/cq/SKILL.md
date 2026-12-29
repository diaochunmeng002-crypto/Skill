---
name: cq
description: Analyze a real software project and write a small set of senior-level, system-thinking questions with source-grounded answers. Questions should assess architecture, invariants, failure modes, cross-cutting design, and change impact rather than narrow line-level trivia. Use when the user says "cq", "code quiz", or asks for interview-style project questions. Do not run an interactive mock interview, score the user, or ask generic textbook questions.
metadata:
  short-description: Generate deep project-focused questions and answers
---

# CQ: Code Quiz

Create a small set of difficult, project-specific questions and answer them from
the real source code. Write them as if an experienced staff engineer is asking
about the system, while keeping the result as an offline Q&A document.

## Fixed Purpose

CQ produces one Markdown artifact for reading and project understanding. It is:

- an offline Q&A document, not a live interview;
- source-grounded, not a generic programming quiz;
- selective and deep, not a long trivia list.
- aimed at system understanding and interview-style reasoning, not line-level
  code recall.
- a Q&A document: every question has a suitable source-grounded reference
  answer, collapsed by default for self-testing.

Do not:

- ask the user questions and wait for answers;
- simulate an interviewer;
- score or grade the user;
- generate generic questions unrelated to the repository;
- modify product code;
- create several report files.

## Interviewer Altitude

Every default question should be answerable as a 2-5 minute spoken response by
someone who understands the system. It should require the responder to:

- name the important components and responsibilities;
- explain a design decision or invariant;
- connect behavior across several modules;
- identify a tradeoff, failure mode, or consequence;
- discuss what happens when requirements, scale, or dependencies change.

Use implementation details such as config flags, branches, classes, or exact
call paths as evidence in the answer. Do not make those details the subject of
the question.

Bad question style:

- "Why does changing parameter X replace config file Y?"
- "Which method overrides this method at runtime?"
- "What happens when this boolean is false?"
- "Which line emits the completion marker?"

Good question style:

- "What is the system's configuration/ownership model, and which invariants
  make safe customization possible?"
- "What is the core execution loop and state machine, and how do failures move
  the system between states?"
- "How are cost, retries, cancellation, and completion coordinated so one
  failure cannot violate another subsystem's assumptions?"
- "Where is the trust boundary between model output and privileged execution,
  and which protections are architectural rather than prompt-based?"

## Input

Use the strongest available project source:

1. explicit local repository or project path;
2. current workspace checkout;
3. a public repository URL when no local checkout is available.

If a public repository is used, record the repository URL, branch or tag, and
commit if available. Prefer a local checkout for exact line references.

Do not generate questions from a project name or README alone when the source
code is unavailable.

## Output

Write one Markdown file:

```text
<workspace>/study/cq_yyyyMMdd_HHmmss.md
```

- Create `study/` when needed.
- Use local time for the timestamp.
- Do not overwrite an existing quiz.
- Honor an explicit output path or filename from the user.
- Keep output in the user's language; default to Chinese when the user writes
  in Chinese.

## Workflow

1. Identify the project and exact revision under analysis.
2. Inspect the source that is needed to understand the project:
   - project manifests, entry points, configuration, and runtime wiring;
   - main orchestration, state transitions, persistence, external integrations,
     concurrency, retry, failure, and security boundaries;
   - tests or documentation when they provide evidence about intended behavior.
3. If a recent CA report set exists for the same project and revision, use the
   reading map, static call stack, and diagrams as leads. Verify every important
   claim in the source before writing the answer.
4. Choose questions that expose how this project works and why it was designed
   that way. Start from system-level questions, then select the few code details
   needed to answer them.
5. Write each answer from source evidence. Do not copy large code blocks.
6. Validate that every question is project-specific, every answer is supported,
   and the final document contains no generic filler.

## Number and Difficulty

- Default: **5 questions**.
- User asks for fewer or "问题少一点": 3 questions.
- User asks for broader coverage: 7-8 questions maximum.
- Default difficulty should mix meaningful architecture/loop questions with
  deeper reliability, state, concurrency, security, or change-impact questions.

Do not add weak questions just to reach the target count. Fewer strong questions
are better.

## Default Question Portfolio

For an ordinary project, choose five questions resembling:

1. **System model** - core boundaries, ownership, and why the architecture has
   this shape.
2. **Execution model** - the primary loop/state machine from input to outcome.
3. **Reliability model** - retries, cancellation, partial failure, idempotency,
   or recovery.
4. **Cross-cutting design** - configuration, observability, privacy/security,
   resource limits, or persistence as appropriate.
5. **Evolution and tradeoff** - what breaks or must change under concurrency,
   scale, multiple providers, new capabilities, or stronger correctness.

Adapt the selection to the actual system. Do not force a category that the
repository does not meaningfully implement.

## What Makes a Question Deep

A question is suitable only when it does at least one of the following:

- requires understanding two or more modules and their interaction;
- asks about ownership, abstraction boundaries, or design tradeoffs;
- traces state or data across creation, mutation, persistence, and cleanup;
- reasons about retries, cancellation, partial failure, or idempotency;
- reasons about concurrency, ordering, resource limits, or performance;
- examines security and privacy boundaries;
- considers what breaks when a provider, storage layer, or requirement changes;
- connects source behavior to tests, logging, or operational evidence.

Avoid:

- yes/no questions;
- glossary questions such as "What is REST?" or "What is a GIL?";
- questions answered by reading a single obvious line;
- generic best-practice questions that do not name project mechanisms;
- invented bugs or claims unsupported by the code.
- narrow parameter semantics, local variable behavior, or "why does this exact
  branch/default value work this way?";
- questions whose answer is a line-by-line trace of one method;
- code-review nits disguised as interview questions.

## Project-Centered Topic Selection

Choose relevant angles based on the actual project. Typical areas are:

- architecture and responsibility boundaries;
- entry, bootstrap, and end-to-end request flow;
- configuration, dependency injection, and runtime wiring;
- state ownership and lifecycle;
- LLM, tool, queue, or external-service orchestration when present;
- persistence, consistency, and recovery;
- retries, cancellation, partial failure, and idempotency;
- concurrency, blocking, resource use, and bottlenecks;
- authentication, authorization, secrets, and data exposure;
- testing gaps, observability, deployment, and failure diagnosis;
- impact of changing one core implementation or dependency.

Do not mechanically include every category. Select the few areas that best
explain this repository.

## Answer Requirements

Each answer should be deep but not bloated. Aim for several concise paragraphs
or a compact structured explanation, not an exhaustive walkthrough of every
branch.

Provide a suitable reference answer rather than claiming there is one absolute
answer. Separate:

1. **Direct conclusion** - the best concise answer to the system question.
2. **Current implementation** - what this project actually does, using real
   components, mechanisms, and source evidence.
3. **Design rationale and tradeoffs** - why the design can be reasonable, what
   it protects, and what costs or failure modes it introduces.
4. **Improvement options** - if suggesting a redesign, label it clearly as a
   recommendation rather than current behavior.
5. **Confidence boundary** - distinguish source-confirmed behavior, static
   inference, and claims requiring runtime verification.

Each answer should:

- directly answer the question;
- name real project files, modules, classes, functions, configuration, or data;
- explain behavior and rationale, not merely restate code;
- identify a consequence, tradeoff, limitation, or failure mode;
- cite exact source locations;
- distinguish source-confirmed behavior from static inference;
- avoid claiming runtime performance or concurrency facts without evidence.
- mention implementation details only when they prove the system-level point.
- explain a defensible answer, not pretend every design question has a single
  universally correct solution.

Each question should include:

- one short, high-altitude question;
- the answer;
- source references;
- two or three deeper implications or follow-up thoughts.

## Collapsible Answers

By default, keep the question visible and hide the reference answer, evidence,
improvement options, and deeper points inside a native Markdown HTML
`<details>` block:

```html
<details>
<summary>查看参考答案</summary>

...answer Markdown...

</details>
```

- Use `<details>` without `open`; answers must be collapsed by default.
- Use the stable summary text `查看参考答案`.
- Keep a blank line after `</summary>` and before `</details>` so Markdown
  content renders inside the block.
- Do not use JavaScript, custom CSS, images, or a screenshot for collapsing.
- Do not leak answer points, source conclusions, or improvement options outside
  the details block.
- Omit `<details>` only when the user explicitly asks for all answers visible.

## Markdown Template

````markdown
# CQ Code Quiz：<project name>

生成时间：<timestamp>
项目：<repository or workspace>
版本：<commit, branch, or "not a git repository">
分析范围：<main modules inspected and exclusions>

---

## Q1. <question>

### 问题

<one concise interviewer-style question that names the system concern, not a
local variable or branch>

<details>
<summary>查看参考答案</summary>

#### 结论

<concise direct answer>

#### 当前实现

<what this project actually does and why>

#### 设计取舍

<benefits, costs, limitations, and alternatives>

#### 源码依据

- [`relative/path.ext:start-end`](relative/path.ext)
- [`another/path.ext:line`](another/path.ext)

#### 深入点

- <implication or change impact>
- <failure mode or tradeoff>
- <what evidence would strengthen confidence>

#### 置信边界

- 源码已确认：<verified facts>
- 静态推断：<reasonable but unproven behavior>
- 需要运行验证：<runtime or benchmark evidence still required>

</details>

---

## Q2. <question>

...
````

Replace the example link targets with actual project paths. Use relative paths
from the analysis workspace when possible.

## Evidence Rules

- Prefer `relative/path:lineStart-lineEnd` references.
- Use exact identifiers and component names from the project.
- Do not quote secrets, tokens, credentials, or personal data.
- When source and runtime behavior may differ, write "静态推断" and explain what
  runtime evidence would confirm it.
- If an answer cannot be supported, replace the question with one that can.

## Final Quality Check

Before writing the file:

1. Every question is about this repository.
2. Every question could plausibly be asked in a senior engineer/system interview.
3. Question titles are short and do not center on a local branch, boolean,
   parameter, or method name.
4. At least most questions require connecting several components and explaining
   a tradeoff, invariant, failure mode, or change impact.
5. Every answer contains project-specific mechanics and consequences without
   becoming an exhaustive line-by-line walkthrough.
6. Every answer clearly separates current implementation from recommendations.
7. Every answer has credible source links and a confidence boundary.
8. Generic textbook questions and low-level code-review nits have been removed.
9. Every answer block uses a closed `<details>` with `查看参考答案`.
10. No interview interaction or scoring is included.
11. The document contains one readable Markdown file and no code changes.
