# 请求 Markdown 格式规范

## 文件命名

```text
<id>_req.txt   原始请求
<id>_req.md    可读视图
<id>_res.txt   原始响应
```

示例：

```text
000001_req.md
000001_req.txt
000001_res.txt
```

## 文档结构

```markdown
# LLM Request 000001

- Timestamp: `2026-12-18T21:15:31.101901+08:00`
- Session: `20261218_211531`
- Model: `openai/deepseek-flash`
- Stream: `True`
- Temperature: `0`
- Timeout: `600`
- Messages: `2`
- Raw payload: [000001_req.txt](000001_req.txt)

## Message overview
- [01 system](#01-system) — 1191 chars / 32 lines
- [02 user](#02-user) — 37 chars / 1 line

## <a href="#llm-request-000001" title="返回顶部"><small>↑</small></a>&nbsp;01 system

- 1191 chars / 32 lines

````text
完整正文，保留真实换行。
````

## <a href="#llm-request-000001" title="返回顶部"><small>↑</small></a>&nbsp;02 user

- 37 chars / 1 line

````text
完整正文，不截断。
````
```

## 标题与锚点

- H1：`# LLM Request <id>`，锚点为 `#llm-request-<id>`。
- 消息标题：使用 `01 system`、`02 user` 这样的 ASCII 编号和 role。
- overview：`- [01 system](#01-system) — ...`。
- 返回顶部链接必须写在同一标题行。
- 不要把 `↑` 和标题正文用普通空格连接；使用 `</a>&nbsp;01 system`。

## 正文规则

- 字符串 `content` 直接使用解析后的值。
- `\r\n` 和 `\r` 统一为 `\n`。
- 空行原样保留。
- 不添加“已截断”或省略号。
- 不生成额外正文文件。

## 代码块

动态选择围栏长度：

```python
longest = max((len(m) for m in re.findall(r"`+", content)), default=0)
fence = "`" * max(4, longest + 1)
```

围栏语言固定使用 `text`。

## 多模态内容

列表型 content 的处理规则：

- `text` / `input_text`：读取 `text`。
- `image_url` / `input_image`：显示占位，不展开 base64。

示例：

```text
Image file: screenshot.png
[image: data:image/png;base64, 483920 chars, detail=high]
```

## 工具调用

- `messages[].tool_calls`：在正文后添加 `Tool calls:` 和 JSON 代码块。
- `messages[].function_call`：添加 `Function call:` 和 JSON 代码块。

## 统计

- `chars`：渲染后的正文长度。
- `lines`：`content.split("\n")` 的长度；1 行时使用 `1 line`，否则 `lines`。
- overview 和消息小节里的统计保持一致。
