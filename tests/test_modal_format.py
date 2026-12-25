"""Format diagnostics cannot change a terminal trace or export the rejected content."""

import json
import time
import unittest

from evaluation.gateway import modal_api, modal_worker

try:
    import anndata
except ImportError:
    anndata = None

ALIAS = "fixture-model"
MATRIX = [[938259] * 64 for _ in range(8)]


def outcome(content, finish="stop"):
    data = dict(role="assistant", content=content, reasoning_content="secret reasoning")
    reply = dict(model=ALIAS, choices=[dict(message=data, finish_reason=finish)])
    response = modal_worker.request(
        "example.invalid", "unused", {"model": ALIAS}, time.monotonic() + 2,
        lambda *args: (200, reply, 0),
    )
    assert modal_api.decode(ALIAS, reply)[0] == response["trace"]
    return response


class FormatTests(unittest.TestCase):
    def test_fence_is_diagnosed_without_rescoring_or_retaining_output(self):
        result = outcome("```json\n" + json.dumps(MATRIX) + "\n```")
        self.assertEqual(result["trace"], {"error": "invalid"})
        report = result["diagnostic"]
        self.assertTrue(report["fenced"])
        self.assertEqual(report["rows"], 8)
        self.assertEqual(report["widths"], [64] * 8)
        self.assertEqual(report["counts"], "in_range")
        self.assertNotIn("938259", json.dumps(result))
        self.assertNotIn("secret", json.dumps(result))

    def test_extra_text_is_distinct_from_a_standalone_fence(self):
        text = "Explanation\n```json\n" + json.dumps(MATRIX) + "\n```"
        result = outcome(text)
        self.assertEqual(result["trace"], {"error": "invalid"})
        self.assertFalse(result["diagnostic"]["fenced"])
        self.assertTrue(result["diagnostic"]["has_code_block"])
        self.assertNotIn("Explanation", json.dumps(result))

    def test_envelope_shape_and_count_errors_remain_distinct(self):
        text = json.dumps(MATRIX)
        for data, field, expected in [
            ("", "content", "empty"),
            (None, "content", "missing_or_nontext"),
            ([dict(text=text)], "content", "parts"),
            ("secret prefix " + text, "content", "not_json"),
            (json.dumps({"secret": MATRIX}), "content", "object"),
            (json.dumps(MATRIX[:7]), "rows", 7),
            (json.dumps([MATRIX[0][:-1]] + MATRIX[1:]), "widths", [63] + [64] * 7),
            (json.dumps([[False] * 64] * 8), "counts", "not_integers"),
            (json.dumps([[-1] * 64] * 8), "counts", "out_of_range"),
            (json.dumps([[2**31] * 64] * 8), "counts", "out_of_range"),
        ]:
            result = outcome(data)
            self.assertEqual(result["trace"], {"error": "invalid"})
            self.assertEqual(result["diagnostic"][field], expected)
            self.assertNotIn("secret", json.dumps(result))
            self.assertNotIn("938259", json.dumps(result))
        self.assertFalse(outcome(text, "unexpected")["diagnostic"]["stop"])
        self.assertNotIn("diagnostic", outcome(text, "length"))
        self.assertEqual(outcome(text)["trace"], {"prediction": MATRIX})
        self.assertNotIn("diagnostic", outcome(text))

    @unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
    def test_streaming_condition_is_distinct_and_preserves_observations(self):
        from evaluation.gateway import modal_format as fmt
        for track in fmt.TRACKS:
            packet = fmt.packet(track)
            original = fmt.request_body(ALIAS, packet, "provider_default")
            updated = fmt.request_body(ALIAS, packet, fmt.STREAM_POLICY)
            self.assertEqual(original["messages"], packet["messages"])
            self.assertFalse(original["stream"])
            self.assertEqual(original["messages"][1], updated["messages"][1])
            self.assertIn('"counts"', updated["messages"][0]["content"])
            self.assertTrue(updated["stream"] and updated["stream_options"]["include_usage"])
            spec = updated["response_format"]["json_schema"]["schema"]
            self.assertEqual(spec["required"], ["counts"])
            self.assertFalse(spec["additionalProperties"])
            self.assertEqual(spec["properties"]["counts"], fmt.schema_format()["json_schema"]["schema"])
            self.assertFalse({"max_tokens", "max_completion_tokens", "reasoning_effort"} & updated.keys())
            with self.assertRaises(ValueError):
                fmt.request_body(ALIAS, packet, fmt.STREAM_POLICY, 4096)
            with self.assertRaises(ValueError):
                fmt.request_body(ALIAS, packet, "unknown")

    @unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
    def test_controls_vary_one_factor_and_use_only_synthetic_inputs(self):
        from evaluation.gateway import modal_format

        cases = {(t, c): body for t, c, body in modal_format.cases(ALIAS)}
        self.assertEqual(len(cases), 9)
        self.assertEqual(cases, {(t, c): b for t, c, b in modal_format.cases(ALIAS)})
        for track in modal_format.TRACKS:
            base, explicit, schema = [cases[track, c] for c in modal_format.CONDITIONS]
            self.assertEqual(base["messages"][1], explicit["messages"][1])
            self.assertEqual(explicit["messages"][0]["content"],
                             base["messages"][0]["content"] + modal_format.EXPLICIT)
            fmt = schema.pop("response_format")
            self.assertEqual(base, schema)
            spec = fmt["json_schema"]["schema"]
            for length in (8, 64):
                self.assertEqual(spec["minItems"], length)
                self.assertEqual(spec["maxItems"], length)
                spec = spec["items"]
            self.assertEqual(spec, {"type": "integer", "minimum": 0, "maximum": 2**31 - 1})
            payload = json.loads(base["messages"][1]["content"])
            self.assertEqual(set(payload), {"support", "query"})
            self.assertEqual(set(payload["query"]), {"C"})
            self.assertEqual(payload["support"]["tissue"], "synthetic")
            self.assertEqual(payload["support"]["output_shape"], [8, 64])
