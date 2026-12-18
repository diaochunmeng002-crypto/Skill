# LLM Request sample

- Timestamp: `2026-12-18T21:15:31.101901+08:00`
- Session: `example_session`
- Model: `test-model`
- Stream: `True`
- Temperature: `0`
- Timeout: `600`
- Messages: `4`
- Raw payload: [sample_req.txt](sample_req.txt)

## Message overview
- [01 system](#01-system) — 48 chars / 2 lines
- [02 user](#02-user) — 47 chars / 4 lines
- [03 assistant](#03-assistant) — 0 chars / 1 line
- [04 user](#04-user) — 9 chars / 1 line

## <a href="#llm-request-sample" title="返回顶部"><small>↑</small></a>&nbsp;01 system

- 48 chars / 2 lines

````text
You are a helpful code assistant.
Reply briefly.
````

## <a href="#llm-request-sample" title="返回顶部"><small>↑</small></a>&nbsp;02 user

- 47 chars / 4 lines

````text
Explain this snippet:
```python
print('hi')
```
````

## <a href="#llm-request-sample" title="返回顶部"><small>↑</small></a>&nbsp;03 assistant

- 0 chars / 1 line


Tool calls:

````json
[
  {
    "id": "call_001",
    "type": "function",
    "function": {
      "name": "read_file",
      "arguments": "{\"path\":\"demo.py\"}"
    }
  }
]
````

## <a href="#llm-request-sample" title="返回顶部"><small>↑</small></a>&nbsp;04 user

- 9 chars / 1 line

````text
Continue.
````
