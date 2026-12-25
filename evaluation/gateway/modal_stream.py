"""Private, bounded SSE transport for the separate schema-constrained trial."""

from contextlib import closing, suppress
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection
import json
import random
import socket
import threading
import time

from . import adapter, modal_api


def _events(response):
    """Frame complete UTF-8 events, ignoring keepalives and bounding each frame."""
    frame = bytearray()
    while line := response.readline(adapter.LIMIT + 1):
        adapter.check(len(line) <= adapter.LIMIT and line.endswith(b"\n"))
        line = line.rstrip(b"\r\n")
        if not line:
            if frame:
                yield frame.decode("utf-8").strip()
                frame.clear()
        elif line.startswith(b"data:"):
            value = line[5:].removeprefix(b" ")
            adapter.check(len(frame) + len(value) + 1 <= adapter.LIMIT)
            frame.extend(value)
            frame.append(10)
    # EOF, including a complete-looking array without [DONE], is ambiguous.
    raise HTTPException("Incomplete stream")


def _counts_object(pairs):
    # Check the key list before conversion so duplicate keys cannot overwrite values.
    adapter.check(len(pairs) == 1 and pairs[0][0] == "counts")
    return dict(pairs)


class _Attempt:
    """Only structural timing, token counts and a terminal trace leave the worker."""

    def __init__(self, start, deadline, idle):
        self.start = start
        self.deadline = deadline
        self.idle = idle
        self.expiry = min(deadline, time.monotonic() + 900)
        self.sock = None
        self.cancelled = threading.Event()
        self.changed = threading.Event()
        self.status = None
        self.retry_after = None
        self.usage = {}
        self.first_data = self.first_content = self.last = None
        self.gap = 0.0
        self.events = 0

    def check_time(self):
        if self.cancelled.is_set() or time.monotonic() >= self.expiry:
            raise TimeoutError

    def consume(self, response, model, *, wrapped=False):
        answer = bytearray()
        finish = None
        identified = False
        refused = False
        for event in _events(response):
            self.check_time()
            now = time.monotonic()
            if self.last is not None:
                self.gap = max(self.gap, now - self.last)
            if event == "[DONE]":
                if finish is None:
                    raise HTTPException("No finish reason")
                if not identified:
                    return {"error": "model_mismatch"}
                content = answer.decode()
                if wrapped and finish == "stop" and not refused:
                    try:
                        payload = json.loads(content, object_pairs_hook=_counts_object)
                        if type(payload) is not dict:
                            return {"error": "invalid"}
                        content = adapter.encode(payload["counts"]).decode()
                    except (ValueError, RecursionError):
                        return {"error": "invalid"}
                message = dict(role="assistant", content=content, refusal=refused)
                reply = dict(model=model, choices=[dict(message=message, finish_reason=finish)])
                trace, _ = modal_api.decode(model, reply)
                return trace

            chunk = json.loads(event)
            adapter.check(isinstance(chunk, dict))
            if chunk.get("error") is not None:
                return {"error": "errored"}
            if chunk.get("model") is not None:
                if chunk["model"] != model:
                    return {"error": "model_mismatch"}
                identified = True
            if isinstance(chunk.get("usage"), dict):
                for key, source in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens")):
                    value = modal_api._tokens(chunk["usage"], source)
                    if value is not None:
                        self.usage[key] = value
            self.events += 1
            if self.first_data is None:
                self.first_data = now
            self.last = now
            self.expiry = min(self.deadline, now + self.idle)
            if self.events == 1:
                self.changed.set()
            choices = chunk.get("choices")
            if choices == [] and isinstance(chunk.get("usage"), dict):
                continue
            adapter.check(isinstance(choices, list) and len(choices) == 1)
            choice = choices[0]
            adapter.check(isinstance(choice, dict) and choice.get("index", 0) == 0 and finish is None)
            delta = choice.get("delta", {})
            adapter.check(isinstance(delta, dict))
            if delta.get("role") not in (None, "assistant") or delta.get("tool_calls") or delta.get("function_call"):
                return {"error": "invalid"}
            refused = refused or bool(delta.get("refusal"))
            # Never append reasoning, tool arguments or any other field to the answer.
            text = delta.get("content")
            if text is not None:
                adapter.check(isinstance(text, str))
                if text and self.first_content is None:
                    self.first_content = now
                piece = text.encode()
                if len(answer) + len(piece) > adapter.LIMIT:
                    return {"error": "oversized"}
                answer.extend(piece)
            finish = choice.get("finish_reason")
            adapter.check(finish is None or isinstance(finish, str))

    def exchange(self, host, auth, body):
        headers = {"Authorization": auth, "Content-Type": "application/json", "Accept": "text/event-stream"}
        with closing(HTTPSConnection(host, timeout=900, context=adapter.tls_context())) as conn:
            conn.connect()
            self.sock = conn.sock
            self.check_time()
            conn.request("POST", "/v1/chat/completions", adapter.encode(body), headers)
            with closing(conn.getresponse()) as response:
                self.status = response.status
                if self.status == 429:
                    self.retry_after = _delay(response.getheader("Retry-After"))
                if self.status != 200:
                    return {"error": f"http_{self.status}"}
                content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip()
                if content_type.lower() != "text/event-stream":
                    return {"error": "not_sse"}
                fmt = body["response_format"].get("json_schema", {})
                wrapped = fmt.get("schema", {}).get("type") == "object"
                return self.consume(response, body["model"], wrapped=wrapped)

    def bounded(self, host, auth, body):
        # Socket timeouts alone can be extended indefinitely by partial headers or
        # SSE comments. Bound the whole exchange, including connection setup.
        done = threading.Event()
        trace = {"error": "transport_error"}

        def run():
            nonlocal trace
            try:
                trace = self.exchange(host, auth, body)
            except TimeoutError:
                trace = {"error": "timeout"}
            except (OSError, HTTPException, ValueError, RecursionError, OverflowError):
                trace = {"error": "transport_error"}
            finally:
                done.set()
                self.changed.set()

        threading.Thread(target=run, daemon=True).start()
        while not done.is_set():
            left = self.expiry - time.monotonic()
            if left <= 0:
                self.cancelled.set()
                if self.sock is not None:
                    with suppress(OSError):
                        self.sock.shutdown(socket.SHUT_RDWR)
                return {"error": "timeout"}
            self.changed.wait(left)
            self.changed.clear()
        return trace

    def timing(self, trace):
        def offset(t):
            return None if t is None else round(t - self.start, 3)

        now = time.monotonic()
        data = dict(elapsed_s=offset(now), first_data_s=offset(self.first_data),
                    first_content_s=offset(self.first_content), max_gap_s=round(self.gap, 3),
                    events=self.events)
        if trace.get("error") == "timeout":
            data["timeout_phase"] = ("wall" if self.expiry == self.deadline
                                     else "first_data" if self.last is None else "idle")
            if self.last is not None:
                data["max_gap_s"] = round(max(self.gap, now - self.last), 3)
        return data


def _delay(value):
    if value:
        try:
            return max(0, int(value) if value.isdigit() else parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    return 0


def request(host, authorization, body, *, total=3600, idle=600):
    """Allow a 900 s initial queue. Only explicit HTTP 429 can trigger another POST."""
    adapter.check(body.get("stream") is True and body.get("response_format", {}).get("type") == "json_schema")
    adapter.check(0 < total <= 3600 and idle > 0)
    start = time.monotonic()
    deadline = start + total
    retries = 0
    while True:
        attempt = _Attempt(start, deadline, idle)
        trace = attempt.bounded(host, authorization, body)
        result = dict(http=attempt.status, trace=trace, usage=dict(attempt.usage),
                      rate_retries=retries, timing=attempt.timing(trace))
        if attempt.status in (400, 401, 403, 404, 405, 413, 422):
            result["rejected"] = attempt.status
        if trace.get("error") != "http_429":
            return result
        delay = max(attempt.retry_after or 0, random.uniform(1, min(45, 2 ** min(6, retries + 1))))
        if time.monotonic() + delay >= deadline:
            result["rejected"] = "deadline"
            return result
        time.sleep(delay)
        retries += 1
