"""SSE transport tests with synthetic responses. No external service or secrets."""

from http.client import HTTPResponse
from io import BufferedReader, BytesIO
import json
from threading import Event
import unittest
from unittest.mock import Mock, patch

from evaluation.gateway import modal_stream as stream

MODEL = "fixture/model"
BODY = {"model": MODEL, "stream": True, "response_format": {"type": "json_schema"}}
MATRIX = [[j for j in range(64)] for _ in range(8)]
TEXT = json.dumps(MATRIX)
END = b"data: [DONE]\r\n\r\n"


def chunk(text=None, finish=None, **extra):
    delta = {"content": text, **extra}
    value = {"model": MODEL, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return b"data: " + json.dumps(value).encode() + b"\n\n"


class Response(BytesIO):
    def __init__(self, events=b"", status=200, **headers):
        super().__init__(events)
        self.status = status
        self.headers = {"Content-Type": "text/event-stream; charset=utf-8", **headers}

    def getheader(self, key, default=None):
        return self.headers.get(key, default)


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.conn = self.enterContext(patch.object(stream, "HTTPSConnection")).return_value
        self.enterContext(patch.object(stream.adapter, "tls_context"))

    def call(self, *responses, **kwargs):
        self.conn.getresponse.side_effect = responses
        return stream.request("host.modal.direct", "fixture-authorization", BODY, **kwargs)

    def test_complete_stream_with_hidden_reasoning_and_final_usage(self):
        wire = (b": ping\r\n\r\nevent: message\r\n" +
                chunk(role="assistant", reasoning_content="private reasoning") +
                chunk(TEXT[:73]) + chunk(TEXT[73:], "stop") +
                b'data: {"choices": [],\r\ndata: "usage": {"prompt_tokens": 17, "completion_tokens": 23}}\r\n\r\n' +
                END)
        response = Response(wire)
        out = self.call(response)
        self.assertEqual(out["trace"], {"prediction": MATRIX})
        self.assertEqual(out["usage"], {"input_tokens": 17, "output_tokens": 23})
        self.assertTrue(response.closed)
        self.assertEqual(out["timing"]["events"], 4)
        self.assertLessEqual(out["timing"]["first_data_s"], out["timing"]["first_content_s"])
        self.assertLessEqual(out["timing"]["first_content_s"], out["timing"]["elapsed_s"])
        self.assertGreaterEqual(out["timing"]["max_gap_s"], 0)
        self.assertNotIn("private", json.dumps(out))
        self.assertNotIn("fixture-authorization", json.dumps(out))
        self.assertEqual(json.loads(self.conn.request.call_args.args[2]), BODY)

    def test_object_envelope_permits_only_the_single_counts_key(self):
        schema = {"type": "json_schema", "json_schema": {"schema": {"type": "object"}}}
        body = dict(BODY, response_format=schema)
        good = json.dumps({"counts": MATRIX})
        for payload in (good, TEXT, json.dumps({"counts": MATRIX, "note": 1}),
                        json.dumps({"counts": MATRIX[:-1]}), json.dumps({"counts": [[1] * 65] * 8}),
                        '{"counts":null,"counts":' + TEXT + '}', '{"counts":null}'):
            self.conn.getresponse.side_effect = [
                Response(chunk(payload[:10]) + chunk(payload[10:], "stop") + END)]
            reply = stream.request("example.modal.direct", "fixture", body)
            self.assertEqual(reply["trace"], {"prediction": MATRIX} if payload == good
                             else {"error": "invalid"})

    def test_chunked_http_can_split_utf8_and_event_boundaries(self):
        data = (b": control\r\n\r\n" + chunk(reasoning_content="private").replace(b"private", "世界".encode())
                + chunk(TEXT, "stop") + END)
        wire = bytearray(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
                         b"Content-Type: text/event-stream\r\n\r\n")
        for i in range(0, len(data), 5):
            part = data[i:i + 5]
            wire.extend(b"%x\r\n%s\r\n" % (len(part), part))
        wire.extend(b"0\r\n\r\n")
        sock = Mock()
        sock.makefile.return_value = BufferedReader(BytesIO(wire))
        response = HTTPResponse(sock)
        response.begin()
        out = self.call(response)
        self.assertEqual(out["trace"], {"prediction": MATRIX})
        self.assertNotIn("世界", json.dumps(out, ensure_ascii=False))

    def test_active_stream_can_deliver_first_content_after_fifteen_minutes(self):
        events = [chunk(reasoning_content="private"), chunk(reasoning_content="private"),
                  chunk(json.dumps({"counts": MATRIX}), "stop"), END]
        with patch.object(stream.time, "monotonic", return_value=0) as clock:
            attempt = stream._Attempt(0, 3600, 600)

            def timed_events(_):
                for instant, event in zip([1, 500, 931, 934], events):
                    clock.return_value = instant
                    yield event.decode().removeprefix("data: ").strip()

            with patch.object(stream, "_events", timed_events):
                trace = attempt.consume(None, MODEL, wrapped=True)
            self.assertEqual(trace, {"prediction": MATRIX})
            self.assertEqual(attempt.timing(trace)["first_content_s"], 931)
            self.assertEqual(attempt.timing(trace)["elapsed_s"], 934)

    def test_provider_length_exhaustion_with_no_answer_is_not_a_timeout(self):
        wire = (chunk(finish="length", reasoning_content="private") +
                b'data: {"choices":[],"usage":{"completion_tokens":249152}}\n\n' + END)
        out = self.call(Response(wire))
        self.assertEqual(out["trace"], {"error": "max_tokens"})
        self.assertIsNone(out["timing"]["first_content_s"])
        self.assertNotIn("timeout_phase", out["timing"])
        self.assertEqual(out["usage"]["output_tokens"], 249152)
        self.conn.request.assert_called_once()

    def test_no_prediction_from_partial_malformed_or_conflicting_stream(self):
        good = chunk(TEXT, "stop")
        for wire in [
            good, chunk(TEXT) + END, good + chunk("trailing") + END,
            b"data: {broken}\n\n" + good + END,
            good.replace(b'"index": 0', b'"index": 2') + END,
            b"data: [DONE]\n\n", good + b"data: [DONE]",
        ]:
            with self.subTest(wire_size=len(wire)):
                out = self.call(Response(wire))
                self.assertEqual(out["trace"], {"error": "transport_error"})

    def test_error_details_are_sanitized(self):
        for wire, code in [
            (chunk(TEXT, "length"), "max_tokens"),
            (chunk(TEXT, "content_filter"), "refusal"),
            (chunk(TEXT, "stop", refusal="private"), "refusal"),
            (chunk("private", "stop"), "invalid"),
            (chunk(TEXT, "stop", tool_calls=[{"private": "private"}]), "invalid"),
            (chunk(TEXT, "stop").replace(MODEL.encode(), b"private"), "model_mismatch"),
            (b'data: {"error": {"message": "private"}}\n\n', "errored"),
        ]:
            out = self.call(Response(wire + END))
            self.assertEqual(out["trace"], {"error": code})
            self.assertNotIn("private", json.dumps(out))

    def test_non_streaming_or_schema_free_requests_do_not_send(self):
        for body in (dict(BODY, stream=False), dict(BODY, response_format={})):
            with self.assertRaises(ValueError):
                stream.request("host.modal.direct", "auth", body)
        self.conn.connect.assert_not_called()
        self.conn.request.assert_not_called()

    def test_output_limit_applies_to_entire_answer(self):
        with patch.object(stream.adapter, "LIMIT", 512):
            out = self.call(Response(chunk("z" * 300) + chunk("z" * 300, "stop") + END))
        self.assertEqual(out["trace"], {"error": "oversized"})

    def test_429_backoff_and_refusal_to_replay_other_errors(self):
        with patch.object(stream.time, "sleep") as sleep:
            out = self.call(Response(status=429, **{"Retry-After": "10"}),
                            Response(chunk(TEXT, "stop") + END))
            self.assertEqual(out["trace"], {"prediction": MATRIX})
            self.assertEqual(out["rate_retries"], 1)
            sleep.assert_called_once_with(10)
        for status in (400, 401, 403, 307, 502, 503):
            self.conn.reset_mock()
            out = self.call(Response(b"private", status=status))
            self.assertEqual(out["trace"], {"error": f"http_{status}"})
            self.assertEqual(out.get("rejected"), status if status in (400, 401, 403) else None)
            self.assertNotIn("private", json.dumps(out))
            self.conn.request.assert_called_once()
        self.assertEqual(self.call(Response(status=429, **{"Retry-After": "5000"}))["rejected"], "deadline")
        self.assertEqual(self.call(Response(**{"Content-Type": "application/json"}))["trace"],
                         {"error": "not_sse"})

    def test_transport_exceptions_are_terminal(self):
        for exc, code in [(TimeoutError("private"), "timeout"), (ConnectionResetError("private"), "transport_error")]:
            self.conn.reset_mock()
            out = self.call(exc)
            self.assertEqual(out["trace"], {"error": code})
            self.assertNotIn("private", json.dumps(out))
            self.conn.request.assert_called_once()

    def test_absolute_and_idle_timeouts_interrupt_blocked_stream(self):
        for case, total, idle in [("idle", 2, .06), ("wall", .06, 2)]:
            stop = Event()
            response = Response(chunk(TEXT, "stop"))
            read = response.readline

            def stall(*args):
                line = read(*args)
                if not line:
                    stop.wait(1)
                return line

            response.readline = stall
            self.conn.sock.shutdown = Mock(side_effect=lambda *_: stop.set())
            out = self.call(response, total=total, idle=idle)
            self.assertEqual(out["trace"], {"error": "timeout"})
            self.assertEqual(out["timing"]["timeout_phase"], case)
            self.assertTrue(stop.is_set())
            self.assertLess(out["timing"]["elapsed_s"], .9)
