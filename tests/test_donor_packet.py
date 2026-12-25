"""Synthetic inputs for the opt-in, aligned human donor preview."""

from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from evaluation.gateway.adapter import messages


def example():
    panel = dict(
        species="Human",
        modality="rna",
        assay="fixture",
        feature_ids=[f"id{i}" for i in range(64)],
        feature_names=[f"gene{i}" for i in range(64)],
    )
    support = dict(
        track="donor",
        tissue="example",
        giver=deepcopy(panel),
        receiver=panel,
        anchor_block_sizes=[11, 11, 10],
        paired_anchors=False,
        output_shape=[8, 64],
        A=[[1] * 64 for _ in range(32)],
        B=[[2] * 64 for _ in range(32)],
    )
    return dict(support=support, query=dict(C=[[3] * 64 for _ in range(16)]))


def packet(body):
    return dict(
        messages=[
            dict(role="system", content="fixture"),
            dict(role="user", content=json.dumps(body)),
        ]
    )


class DonorPacketTests(unittest.TestCase):
    def test_direct_preview_only(self):
        body = example()
        request = packet(body)
        with self.assertRaises(ValueError):
            messages(request, "predict")
        _, text = messages(request, "predict", allow_donor=True)
        self.assertEqual(json.loads(text), body)
        decision = dict(
            objective="fixture",
            schema="fixture",
            rules=dict.fromkeys(
                ("all", "nearest", "marginal", "cell-poisson", "shrink", "poisson"), ""
            ),
            support=body["support"],
            trials=[],
            feedback="blind",
            remaining=4,
            available=[],
            committed=None,
        )
        with self.assertRaises(ValueError):
            messages(decision, "decide", allow_donor=True)

    def test_require_identical_named_human_rna_panels(self):
        for change in [
            dict(species="Mouse"),
            dict(modality="protein"),
            dict(feature_ids=["repeated"] * 64),
            dict(feature_names="x" * 64),
            dict(donor="private"),
        ]:
            body = example()
            for role in ("giver", "receiver"):
                body["support"][role].update(change)
            with self.assertRaises(ValueError):
                messages(packet(body), "predict", allow_donor=True)
        for field in ("feature_ids", "feature_names"):
            body = example()
            body["support"]["giver"][field].reverse()
            with self.assertRaises(ValueError):
                messages(packet(body), "predict", allow_donor=True)
        body = example()
        body["support"].update(dict.fromkeys(("giver", "receiver"), dict(modality="rna", width=64)))
        with self.assertRaises(ValueError):
            messages(packet(body), "predict", allow_donor=True)

    def test_require_full_inputs_without_private_fields(self):
        for mutate in [
            lambda s, q: s.pop("A"),
            lambda s, q: s["B"].pop(),
            lambda s, q: q.update(C=q["C"][:8]),
            lambda s, q: s.update(paired_anchors=True),
            lambda s, q: s.update(comparison_id=12),
            lambda s, q: q.update(D=[]),
        ]:
            body = example()
            mutate(body["support"], body["query"])
            with self.assertRaises(ValueError):
                messages(packet(body), "predict", allow_donor=True)

    def test_serializer_requires_explicit_opt_in(self):
        try:
            from evaluation.pilot_catalog import request_packet
        except ImportError:
            self.skipTest("Install alpha/requirements.txt")
        body = example()
        episode = Mock()
        episode.support.return_value = body["support"]
        episode.query.return_value = body["query"]
        with self.assertRaises(ValueError):
            request_packet(episode)
        result = request_packet(episode, allow_donor=True)
        self.assertEqual(json.loads(result["messages"][1]["content"]), body)
        episode.reference.assert_not_called()
