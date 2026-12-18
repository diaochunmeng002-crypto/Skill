# 设计取舍与经验

## 两个阶段，一份事实来源

`LLMExchangeLogger` 在 LLM 调用边界采集原始输入和输出，优先保存：

```text
000001_req.txt
000001_res.txt
```

`req.txt` 成功写完后，再从同一份 payload 生成 `000001_req.md`。Markdown
属于可删除、可重建的派生视图；`res.txt` 不生成 `res.md`。

采集、请求渲染、响应写入必须互相隔离。任何日志步骤的失败都不能改变模型调用
参数、响应内容或流式迭代行为。

## 为什么保留 raw txt

LLM 请求的原始 JSON 是排查协议、字段、转义和重放的唯一可靠数据源。Markdown 只是便于阅读的派生视图。

因此不要：

- 用 Markdown 替代原始请求；
- 在生成 Markdown 后修改 raw JSON；
- 为了可读性直接全局替换 raw JSON 中的 `\n`。

直接替换 `\n` 会把合法 JSON 变成非标准文本，而且无法区分真实换行和代码字符串里的字面量 `\n`。

## 为什么消息完整展示

已经尝试过：

1. 在 Markdown 中同时保存 raw JSON 和展开视图：内容重复，文件太长。
2. 长消息预览 + 链接到额外 txt：额外文件太多，跳转体验差。
3. 预览 + 页面底部完整内容：同一内容出现两次，仍然冗余。

最终选择：**每条消息直接在对应小节写全文**。

## 标题锚点

不要把 `<a id="..."></a>` 作为主要导航方案。在部分 VS Code Markdown 预览环境中它会被清理或不能作为可靠跳转目标。

使用 Markdown 原生标题锚点：

```markdown
## 02 user
```

overview 链接到 `#02-user`。

## 返回顶部图标

返回顶部使用：

```markdown
<a href="#llm-request-000001" title="返回顶部"><small>↑</small></a>&nbsp;02 user
```

原因：

- `<small>` 比 `<sup>` 更低，视觉基线更合适。
- 图标固定在标题左侧，所有消息天然纵向对齐。
- 需要 `&nbsp;` 而不是普通空格。VS Code 的标题 slug 会删除 `↑`；如果后面跟普通空格，可能留下前导连字符，生成 `-02-user`。`&nbsp;` 会被 slug 正常清除，最终仍是 `02-user`。
- 不要用 `float:right` 或依赖 CSS 的布局，跨渲染器不稳定。

## 代码围栏

消息正文里可能包含 ```` ``` ````。生成器必须动态统计正文中的最长连续反引号，并使用更长的围栏，例如至少四个反引号。

## 为什么标记 warning/error 不写进 req.md

`req.md` 只描述请求本身。响应状态、reasoning 和错误属于 response 日志，不在请求 Markdown 中混入。

## 失败隔离

渲染 Markdown 失败不应：

- 让 raw request writer 失败；
- 禁用 raw request 写入；
- 禁用 response 写入；
- 影响真实 LLM 调用。

记录单独的 `markdown_error`，raw 日志继续工作。

## 已知边界

- 图片使用 `data:` URL 时，不把完整 base64 写进 Markdown，只显示媒体类型、长度和 detail。
- `content` 可能是字符串、列表或空值，不能只做 `str(content)`。
- `tool_calls` 和旧版 `function_call` 需要单独展开。
- 标题锚点目前面向 ASCII 的数字和 role；任务消息正文不受此限制。
- `res.md` 不在当前范围内。
