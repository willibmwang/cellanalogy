"""Offline synthetic tests for the paired Modal transport."""

import json
import unittest

from evaluation.gateway.modal_api import decode, make_body

REPO = "example/model-1"
MATRIX = [[i] * 64 for i in range(8)]
USAGE = {"input_tokens": 401, "output_tokens": 282}


def packet():
    features = [str(i) for i in range(64)]
    panel = dict(species="Human", modality="rna", assay="test",
                 feature_names=features, feature_ids=features)
    support = dict(track="donor", tissue="example", paired_anchors=False,
                   output_shape=[8, 64], anchor_block_sizes=[11, 11, 10],
                   giver=panel, receiver=panel, A=MATRIX * 4, B=MATRIX * 4)
    return dict(messages=[
        dict(role="system", content="test"),
        dict(role="user", content=json.dumps(dict(support=support, query=dict(C=MATRIX * 2)))),
    ])


def reply(reason="stop", **message):
    parts = dict(role="assistant", content=json.dumps(MATRIX), reasoning_content="private")
    parts.update(message)
    return dict(model=REPO, choices=[dict(message=parts, finish_reason=reason)],
                usage=dict(prompt_tokens=401, completion_tokens=282))


class ModalAPITests(unittest.TestCase):
    def test_unchanged_donor_prompt_and_no_extra_fields(self):
        data = packet()
        self.assertEqual(make_body(REPO, data), dict(
            model=REPO, messages=packet()["messages"], stream=False,
        ))
        self.assertEqual(make_body(REPO, data, max_tokens=4096), dict(
            model=REPO, messages=packet()["messages"], max_tokens=4096, stream=False,
        ))
        with self.assertRaises(ValueError):
            make_body(REPO, dict(data, D=MATRIX))
        user = data["messages"][1]
        user["content"] = json.dumps(dict(json.loads(user["content"]), D=MATRIX))
        with self.assertRaises(ValueError):
            make_body(REPO, data)

    def test_exact_output_and_independent_token_fields(self):
        self.assertEqual(decode(REPO, reply()), ({"prediction": MATRIX}, USAGE))
        for meter, expected in (
            (None, (None, None)), ({"completion_tokens": 0}, (None, 0)),
            ({"prompt_tokens": True, "completion_tokens": -1}, (None, None)),
            ({"prompt_tokens": 3, "completion_tokens": "9"}, (3, None)),
        ):
            trace, usage = decode(REPO, dict(reply(), usage=meter))
            self.assertEqual(trace, {"prediction": MATRIX})
            self.assertEqual(usage, dict(input_tokens=expected[0], output_tokens=expected[1]))

    def test_failure_codes_and_no_reasoning_retained(self):
        for data, error in (
            (reply("length"), "max_tokens"),
            (reply("content_filter"), "refusal"),
            (reply(refusal="sensitive"), "refusal"),
            (dict(reply(), model="other"), "model_mismatch"),
            (dict(reply(), error={"message": "private"}), "errored"),
            (reply("tool_calls"), "invalid"),
            (reply(tool_calls=[{}]), "invalid"),
            (dict(reply(), choices=reply()["choices"] * 2), "invalid"),
        ):
            self.assertEqual(decode(REPO, data), ({"error": error}, USAGE))
        for data in (None, [], {}, {"choices": []}):
            self.assertEqual(decode(REPO, data)[0], {"error": "invalid"})

    def test_no_repair_or_coercion(self):
        text = json.dumps(MATRIX)
        for content in (
            None, MATRIX, "analysis " + text, text + " trailing", json.dumps(MATRIX[:-1]),
            json.dumps([[1] * 63] * 8), json.dumps({"prediction": MATRIX}),
            *(json.dumps([[x] * 64] * 8) for x in (-1, 2**31, 1.0, True, "2")),
        ):
            self.assertEqual(decode(REPO, reply(content=content)), ({"error": "invalid"}, USAGE))
