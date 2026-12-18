# CLG 接入说明

## 文件职责

- `scripts/llm_exchange_logger.py`
  - 在 LLM 调用边界采集原始请求和响应；
  - 分配 `000001_req.txt`、`000001_res.txt`；
  - raw request 写完后调用 Markdown 渲染；
  - 提供 fail-open 的非流式和流式接入入口。
- `scripts/llm_exchange_markdown.py`
  - 提供纯渲染函数：

    ```python
    render_request_markdown(payload, metadata...) -> str
    request_markdown_path(request_path) -> Path
    write_request_markdown(request_path, content) -> Path
    ```

- `scripts/render_existing_request.py`
  - 重新渲染已有 `*_req.txt`：

    ```powershell
    python scripts/render_existing_request.py path\to\000001_req.txt
    python scripts/render_existing_request.py path\to\llm_exchanges
    ```

## 推荐接入：直接包装一次 LLM 调用

### 非流式

```python
from llm_exchange_logger import LLMExchangeLogger

payload = {
    "model": "your-model",
    "messages": messages,
}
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

写入顺序：

```text
000001_req.txt
000001_req.md
000001_res.txt
```

### 流式

```python
logger = LLMExchangeLogger(
    "llm_exchanges",
    model=payload["model"],
    stream=True,
)
stream = logger.capture_call(
    lambda: client.chat.completions.create(**payload),
    payload,
)

for chunk in stream:
    # 原样消费 SDK chunk；CLG 不修改内容，也不改变流式透传。
    handle_chunk(chunk)
```

流式响应按原顺序写成 JSON Lines，并在结束后标记 `success`。调用异常或消费者
提前停止时会记录 `error` 或 `incomplete`，但不会替换原异常。

## 接入已有 logger

如果项目已经有统一的 LLM logger，只需在原始请求成功写入并关闭后渲染 Markdown：

```python
from llm_exchange_markdown import (
    render_request_markdown,
    write_request_markdown,
)


def write_request_markdown_after_raw(request_path, payload, metadata):
    try:
        exchange_id = request_path.stem.removesuffix("_req")
        markdown = render_request_markdown(
            payload,
            exchange_id=exchange_id,
            timestamp=metadata["timestamp"],
            session=metadata["session"],
            model=metadata["model"],
            stream=metadata["stream"],
            raw_filename=request_path.name,
        )
        return write_request_markdown(request_path, markdown)
    except Exception as err:
        # raw request/response 仍是事实来源，不因派生视图失败而禁用 logger。
        # 在调用方 logger 自己的 markdown_error 字段中记录 err。
        return None
```

不要把采集挂到每个调用方或业务函数中。优先选择最底层的统一 LLM client
边界，确保主对话、摘要、工具规划、提交说明和重试路径都经过同一入口。

## 固定边界

- 先写 raw request，再生成 `*_req.md`。
- 不修改 `*_req.txt` 和 `*_res.txt` 的载荷语义。
- 不生成 `*_res.md`。
- 不拆分额外正文 txt。
- 不截断消息。
- 不改变模型参数、响应对象、异常或流式 chunk。
- 日志目录不可写、序列化失败或 Markdown 渲染失败时，主 LLM 调用继续工作。
- Markdown 错误与 logger 错误分开保存，避免渲染失败关闭 raw logger。
- 原始日志可能包含提示词、工具参数和敏感数据；默认应显式开启，并在敏感调用
  传入 payload 前完成脱敏或关闭记录。

## 验收

1. 一次非流式调用生成同编号 `req.txt`、`req.md`、`res.txt`。
2. 流式调用原样 yield 所有 chunk，结束时 raw response 状态为 `success`。
3. 用户取消或上游抛错时，原异常类型保持不变，日志标记相应状态。
4. `req.md` 保留真实换行、完整消息和正确锚点。
5. Markdown 渲染失败不影响 raw request/response。
6. 日志目录不可写时，LLM 请求与响应仍正常。
7. 多次调用编号递增，并发调用不覆盖彼此文件。
