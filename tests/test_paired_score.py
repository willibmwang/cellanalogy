"""Synthetic paired-score checks. No measured data, provider keys or external services."""

from dataclasses import replace
import json
from types import SimpleNamespace
import unittest

try:
    import anndata
    import numpy as np
    import pandas as pd
    from scipy.sparse import csr_matrix
except ImportError:
    np = None

if np is not None:
    from evaluation.paired import Pair
    from evaluation.paired_score import (
        WEIGHTS,
        _balanced,
        _margin,
        _outcome,
        add_ranks,
        controls,
        score,
    )


def matrix(n, value):
    return [[value] * 64 for _ in range(n)]


def fixture():
    """Two distinct constant populations, eight real rows and eight disjoint spare rows each."""
    b = list(range(32))
    obs = pd.DataFrame(
        dict(
            source="test",
            donor="one",
            unit="batch",
            cell_type=["anchor"] * 32 + ["X"] * 16 + ["Y"] * 16,
            partition=["context"] * 32 + (["reference"] * 8 + ["context"] * 8) * 2,
        )
    )
    data = csr_matrix(matrix(32, 0) + matrix(16, 1) + matrix(16, 2))
    support = dict(
        B=matrix(32, 0), A=matrix(32, 0), output_shape=[8, 64], anchor_block_sizes=[11, 11, 10]
    )

    def episode(target, start, value):
        task = dict(A=b, B=b, C=[], D=list(range(start, start + 8)), target=target)
        return SimpleNamespace(
            case=SimpleNamespace(matched=task),
            y=data,
            dest_cols=list(range(64)),
            support=lambda: support,
            reference=lambda: np.array(matrix(8, value)),
            query=lambda: {"C": matrix(16, value)},
        )

    x, y = episode("X", 32, 1), episode("Y", 48, 2)
    reader = SimpleNamespace(
        data=SimpleNamespace(obs=obs), tasks=lambda: [x.case.matched, y.case.matched]
    )
    pairs = [
        Pair(i, arm, "test", x, y, (arm + "-x", arm + "-y")) for i, arm in enumerate(WEIGHTS, 1)
    ]
    predictions = {k: {"prediction": matrix(8, n)} for p in pairs for n, k in enumerate(p.keys, 1)}
    return reader, pairs, predictions


@unittest.skipIf(np is None, "Install alpha/requirements.txt")
class PairedScoreTests(unittest.TestCase):
    def setUp(self):
        self.reader, self.pairs, self.answers = fixture()
        self.x, self.y = self.pairs[0].keys

    def grade(self):
        result = score(self.reader, self.pairs, self.answers)
        json.dumps(result, allow_nan=False)
        return result["summary"], result["rows"][0]

    def test_matching_and_reverse_and_permutation(self):
        summary, row = self.grade()
        self.assertEqual((summary["solved"], summary["weighted_pass_pct"]), (3, 100))
        self.assertTrue(summary["eligible_for_rank"])
        self.assertEqual(summary["arms"]["animal-human"]["mmd2"], 0)
        self.assertEqual(summary["arms"]["animal-human"]["within_10pct"], 2)
        self.assertTrue(all(t["real_draws"] == 1 for t in row["targets"]))
        self.assertTrue(row["assignment_gain"] > 0 and row["passed"])
        self.assertFalse(row["reversed"])
        self.assertNotIn("request_sha256", json.dumps(summary))
        self.answers = dict(reversed(list(self.answers.items())))
        self.assertEqual((summary, row), self.grade())
        self.answers[self.x], self.answers[self.y] = self.answers[self.y], self.answers[self.x]
        summary, row = self.grade()
        self.assertTrue(row["reversed"])
        self.assertEqual(row["passed"], 0)
        self.assertEqual(summary["weighted_pass_pct"], 50)
        self.assertEqual(summary["solved"], 2)

    def test_tie_and_one_sided_gain_fail(self):
        self.answers[self.y] = self.answers[self.x]
        _, row = self.grade()
        self.assertEqual((row["assignment"], row["passed"]), (0.5, 0))
        self.answers[self.x] = {"prediction": matrix(8, 0)}
        self.answers[self.y] = {"prediction": matrix(8, 2)}
        _, row = self.grade()
        self.assertTrue(row["match"])
        self.assertFalse(row["passed"])
        self.assertEqual([t["beats_b"] for t in row["targets"]], [False, True])
        near_tie = _outcome((0, 1e-13), (1e-13, 0), (1, 1))
        self.assertEqual((near_tie["assignment"], near_tie["passed"]), (0.5, 0))

    def test_missing_malformed_and_failed_outputs(self):
        for trace, status in [
            (None, "missing"),
            ({"error": "refusal"}, "refusal"),
            ({"prediction": matrix(8, True)}, "invalid"),
            ({"prediction": matrix(7, 1)}, "invalid"),
            ({"prediction": matrix(8, 1), "error": "ambiguous"}, "invalid"),
        ]:
            with self.subTest(status=status):
                if trace is None:
                    del self.answers[self.x]
                else:
                    self.answers[self.x] = trace
                summary, row = self.grade()
                self.assertFalse(summary["eligible_for_rank"])
                self.assertEqual((summary["pairs"], summary["valid_pairs"]), (3, 2))
                self.assertEqual((summary["inputs"], summary["valid_inputs"]), (6, 5))
                self.assertEqual(summary["arms"]["animal-human"]["within_10pct_rate"], 50)
                self.assertFalse(row["valid"] or row["passed"] or row["reversed"])
                self.assertEqual(row["targets"][0]["status"], status)
                self.assertIsNone(row["targets"][0]["mmd2"])
                self.assertEqual(row["targets"][1]["mmd2"], 0)
        self.answers = {}
        summary, _ = self.grade()
        self.assertEqual(summary["weighted_pass_pct"], 0)
        self.assertIsNone(summary["arms"]["animal-human"]["mmd2"])

    def test_invalid_keys_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown request"):
            score(self.reader, self.pairs, {"unexpected": {}})
        with self.assertRaisesRegex(ValueError, "Invalid preview"):
            self.pairs[0] = replace(self.pairs[0], keys=(self.x, self.x))
            self.grade()

    def test_repeated_donor_rotations_have_equal_weight(self):
        rows = [dict(direction="one", donor="a", hit=h) for h in [1, 1, 1]]
        rows += [dict(direction="one", donor="b", hit=0), dict(direction="two", donor="c", hit=0)]
        self.assertEqual(_balanced(rows, "hit"), 0.25)

    def test_target_and_arm_ranks(self):
        scores = {name: score(self.reader, self.pairs, self.answers) for name in ("a", "b")}
        scores["c"] = score(
            self.reader, self.pairs, {**self.answers, self.x: {"prediction": matrix(8, 0)}}
        )
        scores["d"] = score(self.reader, self.pairs, {**self.answers, self.y: {"error": "missing"}})
        scores["b"]["rows"].reverse()
        add_ranks(scores)
        json.dumps(scores, allow_nan=False)
        # A valid target from d counts for that input even though its arm is ineligible.
        self.assertEqual(scores["a"]["rows"][0]["targets"][0]["rank"], 2)
        self.assertEqual(scores["c"]["rows"][0]["targets"][0]["rank"], 4)
        self.assertIsNone(scores["d"]["rows"][0]["targets"][1]["rank"])
        ranks = [x["summary"]["arms"]["animal-human"]["rank"] for x in scores.values()]
        self.assertEqual(ranks, [1.5, 1.5, 3.0, None])
        self.assertEqual(scores["d"]["summary"]["arms"]["human-human"]["rank"], 2.5)
        self.assertEqual(
            scores["d"]["summary"]["directions"][0]["margin"]["decision"], "incomplete"
        )
        scores["a"]["rows"][0]["targets"][0]["request_sha256"] = "unmatched"
        with self.assertRaisesRegex(ValueError, "Different grading inputs"):
            add_ranks(scores)

    def test_matched_margin_by_donor(self):
        rows = [
            dict(valid=True, donor=d, targets=[dict(target="x", mmd2=x, real_mmd2=0.1)])
            for d, x in [(1, 0.1), (1, 0.1), (2, 0.3), (3, 0.5)]
        ]
        margin = _margin(rows)
        self.assertEqual(margin["decision"], "descriptive")
        self.assertAlmostEqual(margin["delta"], 0.19)
        self.assertAlmostEqual(margin["loo_min"], 0.09)
        self.assertAlmostEqual(margin["loo_max"], 0.29)
        rows[0]["valid"] = False
        self.assertIsNone(_margin(rows)["delta"])

    def test_matched_controls_and_gate(self):
        result = controls(self.reader, self.pairs)
        json.dumps(result, allow_nan=False)
        summary = result["summary"]
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["weighted_shortcut_pct"], 25)
        for arm, group in summary["arms"].items():
            self.assertEqual(group["resample-b"]["pass_pct"], 0)
            self.assertEqual(group["independent-b"]["assignment_pct"], 50)
            self.assertEqual(group["real"]["pass_pct"], 100)
            self.assertEqual(group["real"]["reversed_pass_pct"], 0)
            self.assertEqual("copy-c" in group, arm == "human-human")
        # If references become indistinguishable, real target draws no longer separate.
        self.pairs[0].right.reference = self.pairs[0].left.reference
        self.assertFalse(controls(self.reader, self.pairs)["summary"]["passed"])

    def test_missing_arm_cannot_earn_weighted_score_or_pass_controls(self):
        subset = self.pairs[:2]
        summary = score(self.reader, subset, {})["summary"]
        self.assertFalse(summary["eligible_for_rank"])
        self.assertIsNone(summary["weighted_pass_pct"])
        self.assertFalse(controls(self.reader, subset)["summary"]["passed"])
