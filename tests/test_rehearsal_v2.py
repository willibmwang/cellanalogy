"""V2 feedback isolation, pre-query choices, private MMD² and paired inference."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

try:
    import anndata
    import numpy as np
    import pandas as pd
except ImportError:
    np = None

if np is not None:
    from evaluation.protocol import digest
    from evaluation.rehearsal.environment import ACTIONS, blocks
    from evaluation.rehearsal.practice import (
        CONDITIONS,
        checkpoints,
        decide,
        play,
        specificity,
        split_anchors,
        validate,
    )
    from evaluation.rehearsal.uncertainty import blocked_interval
    from evaluation.rehearsal.v2 import collect, verified, schedule
    from evaluation.rehearsal.v2_score import contrast, grade


@unittest.skipIf(np is None, "Install alpha/requirements.txt")
class RehearsalV2Tests(unittest.TestCase):
    def setUp(self):
        self.support = dict(
            A=[[i, 1] for i, n in enumerate((11, 11, 10)) for _ in range(n)],
            B=[[i, 4] for i, n in enumerate((11, 11, 10)) for _ in range(n)],
            anchor_block_sizes=[11, 11, 10],
            output_shape=[8, 2],
        )

    def test_paired_split_is_disjoint_and_reuses_the_same_row_indices(self):
        unique = dict(self.support, A=[[i] for i in range(32)], B=[[i + 100] for i in range(32)])
        fit, diagnostic = split_anchors(blocks(unique), 17)
        for (a, b), (c, d) in zip(fit, diagnostic):
            self.assertEqual(a.shape, (5, 1))
            self.assertEqual(c.shape, (5, 1))
            self.assertEqual(len(set(np.vstack([a, c]).ravel())), 10)
            np.testing.assert_array_equal(a + 100, b)
            np.testing.assert_array_equal(c + 100, d)
        with self.assertRaises(ValueError):
            split_anchors([(np.ones((9, 2)), np.ones((9, 2)))], 0)

    def test_held_queries_distinguish_pooled_from_nearest(self):
        split = split_anchors(blocks(self.support), 17)
        for action in ACTIONS:
            value = specificity(split, action, 1, 7)
            self.assertTrue(np.isfinite(value))
            if action.endswith("/all"):
                self.assertEqual(value, 0)
        self.assertGreater(specificity(split, "marginal/nearest", 1, 7), 0)

    def test_feedback_masking_and_private_support(self):
        for key in ("C", "D", "query", "donor", "target", "reference", "id"):
            with self.assertRaises(ValueError):
                play(dict(self.support, **{key: []}), 0)
        views = []

        def policy(view):
            views.append(view)
            return decide(view)

        runs = play(self.support, 11, policy)
        self.assertEqual(len(views), 15)
        self.assertEqual(runs, play(self.support, 11))
        for mode in CONDITIONS:
            arm = [v for v in views if v["feedback"] == mode]
            self.assertEqual([a["remaining"] for a in arm], [4, 3, 2, 1, 0])
            self.assertEqual(arm[0]["trials"], [])
            self.assertEqual(arm[-1]["available"], [])
            self.assertEqual(arm[-1]["support"], self.support)
            for turn, trial in enumerate(arm[-1]["trials"]):
                expected = {"probe"} | ({"incumbent"} if turn else set())
                if mode != "blind":
                    expected |= {"mmd2", "fold_mmd2", "detection_mae", "spread_error"}
                    self.assertAlmostEqual(trial["mmd2"], np.mean(trial["fold_mmd2"]))
                if mode == "specificity":
                    expected.add("query_gain")
                self.assertEqual(set(trial), expected)
        views[0]["support"]["A"][0][0] = -1
        self.assertEqual(self.support["A"][0][0], 0)
        self.assertEqual(views[1]["support"]["A"][0][0], 0)

    def test_explicit_incumbents_not_posthoc_best(self):
        def policy(view):
            n = len(view["trials"])
            if n == 4:
                return dict(commit=ACTIONS[0])
            if n:
                return dict(probe=ACTIONS[n], incumbent=ACTIONS[n - 1])
            return dict(probe=ACTIONS[0])

        runs = play(self.support, 11, policy)
        for row in runs.values():
            self.assertEqual(checkpoints(row), {1: ACTIONS[0], 2: ACTIONS[1], 4: ACTIONS[0]})
        ep = Mock()
        ep.query.return_value = {"C": [[1, 1]] * 16}
        ep.reference.return_value = np.array([[1, 4]] * 8)
        rows = list(grade([ep], self.support, 11, runs))
        self.assertEqual(len(rows), 9)
        for row in rows:
            if row["probes"] == 4:
                self.assertEqual(row["choice"], ACTIONS[0])
                self.assertEqual(row["vs_first"], 0)
            if row["probes"] == 2:
                self.assertEqual(row["choice"], ACTIONS[1])
                self.assertEqual(row["mmd2"], 0)

    def test_bad_decisions_fail_before_query(self):
        for action in (
            {"probe": ACTIONS[1]},
            {"commit": ACTIONS[0]},
            {"probe": ACTIONS[1], "incumbent": ACTIONS[1]},
            {"probe": ACTIONS[0], "incumbent": ACTIONS[0]},
            {"probe": ACTIONS[1], "incumbent": ACTIONS[0], "D": []},
        ):
            with self.assertRaises(ValueError):
                validate(action, [ACTIONS[0]])
        runs = play(self.support, 11)
        runs["blind"]["history"][1]["incumbent"] = ACTIONS[2]
        ep = Mock()
        with self.assertRaises(ValueError):
            list(grade([ep], self.support, 11, runs))
        ep.query.assert_not_called()
        runs["blind"]["trace_sha256"] = digest(runs["blind"]["history"])
        with self.assertRaises(ValueError):
            list(grade([ep], self.support, 11, runs))
        ep.reference.assert_not_called()

    def test_paired_assignment_rewards_correct_query_and_ties_for_pooled(self):
        left, right = np.zeros((8, 2)), np.ones((8, 2))
        self.assertEqual(contrast(left, right, left, right, 1)[2:], (1, 0))
        self.assertEqual(contrast(right, left, left, right, 1)[2:], (0, 0))
        self.assertEqual(contrast(left, left, left, right, 1)[1:], (0, 0.5, 1))

    def test_blocks_are_shared_across_directions(self):
        idx = pd.MultiIndex.from_product([["left", "right"], [0, 1]], names=["direction", "donor"])
        delta = pd.Series([1, 0, 0, 1], index=idx)
        weights = pd.DataFrame([[50, 1], [1, 3], [3, 2]])
        self.assertEqual(blocked_interval(delta, weights), dict(change=0.5, lower=0.5, upper=0.5))

    def test_animal_filter_and_both_donor_roles(self):
        reader = SimpleNamespace(
            sources={"m": {"species": "Mouse"}, "h": {"species": "Human"}},
            data=SimpleNamespace(obs=pd.DataFrame(dict(donor=["a", "b", "c"]))),
        )
        cases = [
            SimpleNamespace(
                matched=dict(
                    track="species",
                    giver="m",
                    receiver="h",
                    modalities=["rna", "rna"],
                    A=[i],
                    B=[i],
                    anchors=[1, 2, 3],
                    target=4,
                )
            )
            for i in range(3)
        ]
        config = dict(per_direction=1, paired=False, animal_to_human_only=True)
        reverse = SimpleNamespace(matched=dict(cases[0].matched, giver="h", receiver="m"))
        with patch("evaluation.rehearsal.v2.sample", return_value=cases + [reverse]), patch(
            "evaluation.rehearsal.v2.Episode"
        ):
            self.assertEqual(len(list(schedule(reader, config))), 3)
            for role in "AB":
                cases[2].matched[role] = [0]
                with self.assertRaises(ValueError):
                    list(schedule(reader, config))
                cases[2].matched[role] = [2]

    def test_adapter_collects_only_ab_and_rejects_tampered_ledger(self):
        import json

        episode = Mock()
        episode.case.matched = {"id": "fake"}
        episode.support.return_value = self.support

        def fake_call(adapter, phase, view, timeout):
            self.assertEqual(phase, "decide")
            self.assertEqual(view["support"], self.support)
            return decide(view)

        with TemporaryDirectory() as tmp, patch("evaluation.rehearsal.v2.Reader"), patch(
            "evaluation.rehearsal.v2.schedule", return_value=[[episode]]
        ), patch("evaluation.rehearsal.v2.snapshot", return_value=dict(manifest_sha256="one")), patch(
            "evaluation.rehearsal.v2.call", side_effect=fake_call
        ):
            path = Path(tmp) / "local"
            collect(path, seeds=[17], adapter=["stub"])
            episode.query.assert_not_called()
            episode.reference.assert_not_called()
            cfg = json.loads((path / "rehearsal.json").read_text())
            self.assertEqual(cfg["adapter_calls"], 15)
            self.assertEqual(len(list(verified(None, path, cfg))), 1)
            with (path / "choices.jsonl.gz").open("ab") as stream:
                stream.write(b"altered")
            with self.assertRaises(ValueError):
                list(verified(None, path, cfg))

    def test_invalid_adapter_stops_before_more_calls_or_grading(self):
        import json
        from evaluation.runner import AdapterError

        episode = Mock()
        episode.case.matched = {"id": "fake"}
        episode.support.return_value = self.support
        with TemporaryDirectory() as tmp, patch("evaluation.rehearsal.v2.Reader"), patch(
            "evaluation.rehearsal.v2.schedule", return_value=[[episode], [episode]]
        ), patch("evaluation.rehearsal.v2.snapshot", return_value=dict(manifest_sha256="one")), patch(
            "evaluation.rehearsal.v2.call", return_value={"commit": "untried"}
        ) as adapter:
            path = Path(tmp) / "invalid"
            with self.assertRaises(AdapterError):
                collect(path, seeds=[17, 18], adapter=["stub"])
            adapter.assert_called_once()
            cfg = json.loads((path / "rehearsal.json").read_text())
            self.assertEqual(cfg["failures"], 1)
            self.assertEqual(cfg["adapter_calls"], 1)
            with self.assertRaises(ValueError):
                list(verified(None, path, cfg))
            episode.query.assert_not_called()
            episode.reference.assert_not_called()
