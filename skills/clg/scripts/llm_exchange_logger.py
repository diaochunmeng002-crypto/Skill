from __future__ import annotations

import json
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

try:
    from .llm_exchange_markdown import (
        render_request_markdown,
        write_request_markdown,
    )
except ImportError:
    from llm_exchange_markdown import (
        render_request_markdown,
        write_request_markdown,
    )


def _json_value(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    if hasattr(value, "model_dump"):
        try:
            return _json_value(value.model_dump(mode="json"))
        except (TypeError, ValueError):
            return _json_value(value.model_dump())
    if hasattr(value, "dict"):
        try:
            return _json_value(value.dict())
        except (TypeError, ValueError):
            pass
    return str(value)


class LLMExchangeLogger:
    """Capture one raw LLM request/response pair and its request Markdown view."""

    def __init__(
        self,
        root: str | Path,
        *,
        session: str | None = None,
        model: str | None = None,
        stream: bool | None = None,
        enabled: bool = True,
        serializer: Callable[[Any], Any] | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.requested_session = session
        self.model = model
        self.stream = stream
        self.enabled = enabled
        self.serializer = serializer or _json_value
        self.error: Exception | None = None
        self.markdown_error: Exception | None = None
        self.timestamp: datetime | None = None
        self.session_dir: Path | None = None
        self.request_path: Path | None = None
        self.request_markdown_path: Path | None = None
        self.response_path: Path | None = None
        self._request_file = None
        self._response_file = None
        self._response_header_written = False
        self._stream_header_written = False
        self._status_written = False
        self._closed = False

    @classmethod
    def disabled(
        cls,
        *,
        model: str | None = None,
        stream: bool | None = None,
    ) -> "LLMExchangeLogger":
        return cls(
            Path("."),
            model=model,
            stream=stream,
            enabled=False,
        )

    @property
    def last_error(self) -> Exception | None:
        return self.error or self.markdown_error

    def _allocate_session_dir(self) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        if self.requested_session:
            session_dir = self.root / self.requested_session
            session_dir.mkdir(parents=True, exist_ok=True)
            return session_dir

        timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        for suffix in range(1000):
            name = timestamp if suffix == 0 else f"{timestamp}_{suffix:03d}"
            session_dir = self.root / name
            try:
                session_dir.mkdir()
            except FileExistsError:
                continue
            return session_dir
        raise OSError(f"Unable to allocate LLM exchange session in {self.root}")

    def _allocate_exchange_files(self, session_dir: Path) -> None:
        for sequence in range(1, 1_000_001):
            base = f"{sequence:06d}"
            request_path = session_dir / f"{base}_req.txt"
            response_path = session_dir / f"{base}_res.txt"
            try:
                request_file = request_path.open(
                    "x",
                    encoding="utf-8",
                    newline="\n",
                )
            except FileExistsError:
                continue

            try:
                response_file = response_path.open(
                    "x",
                    encoding="utf-8",
                    newline="\n",
                )
            except FileExistsError:
                request_file.close()
                request_path.unlink(missing_ok=True)
                continue

            self.session_dir = session_dir
            self.request_path = request_path
            self.response_path = response_path
            self._request_file = request_file
            self._response_file = response_file
            return
        raise OSError(f"Unable to allocate exchange logs in {session_dir}")

    def _ensure_open(self, payload: dict[str, Any] | None = None) -> bool:
        if not self.enabled:
            return False
        if self.request_path is not None:
            return True

        try:
            if self.timestamp is None:
                self.timestamp = datetime.now().astimezone()
            if payload is not None:
                if self.model is None:
                    self.model = str(payload.get("model") or "unknown")
                if self.stream is None:
                    self.stream = bool(payload.get("stream", False))
            if self.model is None:
                self.model = "unknown"
            if self.stream is None:
                self.stream = False

            session_dir = self._allocate_session_dir()
            self._allocate_exchange_files(session_dir)
            self._response_file.write(
                "LLM Exchange Response\n"
                f"Timestamp: {self.timestamp.isoformat()}\n"
                f"Session: {session_dir.name}\n"
                f"Model: {self.model}\n"
                f"Stream: {self.stream}\n"
                "Status: pending\n\n"
            )
            self._response_file.flush()
            self._response_header_written = True
            return True
        except Exception as err:
            self._disable(err)
            return False

    def _disable(self, err: Exception) -> None:
        self.error = err
        self.enabled = False
        for handle in (self._request_file, self._response_file):
            if handle is not None:
                try:
                    handle.close()
                except OSError:
                    pass
        self._request_file = None
        self._response_file = None
        self._closed = True

    def write_request(self, payload: dict[str, Any]) -> Path | None:
        if not self._ensure_open(payload):
            return None
        try:
            self._request_file.write(
                "LLM Exchange Request\n"
                f"Timestamp: {self.timestamp.isoformat()}\n"
                f"Session: {self.session_dir.name}\n"
                f"Model: {self.model}\n"
                f"Stream: {self.stream}\n\n"
                "## Request payload\n"
                f"{self._dump(payload)}\n"
            )
            self._request_file.close()
            self._request_file = None
        except Exception as err:
            self._disable(err)
            return None

        self._write_request_markdown(payload)
        return self.request_path

    def _dump(self, value: Any, *, indent: int | None = 2) -> str:
        return json.dumps(
            self.serializer(value),
            ensure_ascii=False,
            indent=indent,
            sort_keys=False,
        )

    def _write_request_markdown(self, payload: dict[str, Any]) -> None:
        if self.request_path is None:
            return
        try:
            exchange_id = self.request_path.stem.removesuffix("_req")
            markdown = render_request_markdown(
                payload,
                exchange_id=exchange_id,
                timestamp=self.timestamp.isoformat(),
                session=self.session_dir.name,
                model=self.model,
                stream=self.stream,
                raw_filename=self.request_path.name,
            )
            self.request_markdown_path = write_request_markdown(
                self.request_path,
                markdown,
            )
        except Exception as err:
            self.markdown_error = err

    def capture_call(
        self,
        invoke: Callable[[], Any],
        payload: dict[str, Any],
    ) -> Any:
        """Invoke one LLM call and capture both stream and non-stream responses."""
        self.write_request(payload)
        try:
            response = invoke()
        except BaseException as err:
            self.fail(err)
            raise
        if self.stream:
            return self.wrap_stream(response)
        self.write_response(response)
        return response

    def write_response(self, response: Any) -> None:
        if not self._ensure_open():
            return
        try:
            self._response_file.write("## Raw response\n")
            self._response_file.write(self._dump(response))
            self._response_file.write("\n")
            self._response_file.flush()
        except Exception as err:
            self._disable(err)
            return
        self.success()

    def wrap_stream(self, chunks: Iterable[Any]) -> Iterator[Any]:
        if not self._ensure_open():
            yield from chunks
            return

        source_completed = False
        try:
            for chunk in chunks:
                if self.enabled and self._response_file is not None:
                    try:
                        if not self._stream_header_written:
                            self._response_file.write(
                                "\n## Raw stream chunks (JSON Lines)\n"
                            )
                            self._stream_header_written = True
                        self._response_file.write(self._dump(chunk, indent=None))
                        self._response_file.write("\n")
                        self._response_file.flush()
                    except Exception as err:
                        self._disable(err)
                yield chunk
            source_completed = True
        except BaseException as err:
            self.fail(err)
            raise
        finally:
            if source_completed:
                self.success()
            else:
                self.close()

    def success(self) -> None:
        if not self.enabled or self._closed:
            return
        try:
            self._write_status("success")
        finally:
            self.close()

    def fail(self, err: BaseException) -> None:
        if not self.enabled or self._closed:
            return
        try:
            if self._response_file is not None:
                self._response_file.write("\n## Error\n")
                self._response_file.write(
                    "".join(
                        traceback.format_exception(
                            type(err),
                            err,
                            err.__traceback__,
                        )
                    )
                )
                self._response_file.write("\n")
            self._write_status("error")
        except Exception as log_err:
            self._disable(log_err)
        finally:
            self.close()

    def _write_status(self, status: str) -> None:
        if self._response_file is None:
            return
        try:
            self._response_file.write(f"\n## Status\n{status}\n")
            self._response_file.flush()
            self._status_written = True
        except Exception as err:
            self._disable(err)

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self._response_file is not None and not self._status_written:
                self._write_status("incomplete")
        finally:
            for handle in (self._request_file, self._response_file):
                if handle is not None:
                    try:
                        handle.close()
                    except OSError:
                        pass
            self._request_file = None
            self._response_file = None
            self._closed = True
