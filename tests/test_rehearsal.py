"""Boundaries and failure controls for multi-turn A/B practice."""

import unittest
from unittest.mock import patch

try:
    import anndata
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from evaluation.rehearsal.environment import ACTIONS, Lab, draw, fit, blocks, make_folds
    from evaluation.rehearsal.study import play, diagnostic


@unittest.skipIf(np is None, "Install alpha/requirements.txt")
class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.support = dict(
            A=[[i, 1] for i, n in enumerate([11, 11, 10]) for _ in range(n)],
            B=[[2 * i, 2] for i, n in enumerate([11, 11, 10]) for _ in range(n)],
            anchor_block_sizes=[11, 11, 10],
            output_shape=[8, 2],
        )

    def test_privacy_and_replay(self):
        for key in ["C", "D", "target", "reference", "donor", "id"]:
            with self.assertRaises(ValueError):
                Lab(dict(self.support, **{key: 1}))
        lab = Lab(self.support)
        obs = lab.observe()
        obs["support"]["B"][0][0] = 1000
        self.assertEqual(lab.support["B"][0][0], 0)
        result = play(self.support, 8, 1)
        self.assertEqual(result, play(self.support, 8, 1))
        self.assertEqual(set(t["probe"] for t in result["history"]), set(ACTIONS))

    def test_rotating_folds_never_fit_on_the_test_block(self):
        for held, (state, query, ref, _) in enumerate(make_folds(self.support, 1)):
            centers, others = state
            self.assertEqual(len(others), 2)
            self.assertNotIn(2 * held, np.vstack(others)[:, 0])
            self.assertTrue(np.all(ref[:, 0] == 2 * held))
            self.assertTrue(np.all(query[:, 0] == held))
            self.assertFalse(np.any(np.isclose(centers[:, 0], np.log1p(held))))

    def test_no_feedback_same_budget(self):
        blind = play(self.support, 8, 4, feedback=False)
        self.assertTrue(all(set(r) == {"probe"} for r in blind["history"]))
        self.assertEqual(blind["committed"], ACTIONS[0])
        self.assertEqual(len(blind["history"]), 8)

    def test_budget_and_finality(self):
        lab = Lab(self.support, budget=1)
        with self.assertRaises(ValueError):
            lab.step({"commit": ACTIONS[0]})
        with self.assertRaises(ValueError):
            lab.step({"probe": ACTIONS[0], "D": [1]})
        trial = lab.step({"probe": ACTIONS[0]})
        trial["loss"] = 12345
        self.assertNotEqual(lab.history[0]["loss"], trial["loss"])
        with self.assertRaises(ValueError):
            lab.step({"probe": ACTIONS[1]})
        lab.step({"commit": ACTIONS[0]})
        with self.assertRaises(ValueError):
            lab.step({"probe": ACTIONS[0]})

    def test_feedback_can_change_the_next_action(self):
        def next_probe(loss):
            with patch(
                "evaluation.rehearsal.environment.rehearse",
                side_effect=[{"loss": 2.0}, {"loss": loss}, {"loss": 0.0}, {"loss": 1.0}],
            ):
                return play(self.support, 4, 8)["history"][2]["probe"]

        self.assertNotEqual(next_probe(1), next_probe(3))

    def test_diagnostic_cannot_pick_the_best_hidden_score(self):
        history = [dict(probe=ACTIONS[0], loss=1), dict(probe=ACTIONS[1], loss=0.1)]
        row = list(diagnostic(history, {ACTIONS[0]: 1, ACTIONS[1]: 2}, 1))[-1]
        self.assertEqual(row["choice"], ACTIONS[1])
        self.assertGreater(row["rehearsal_gain"], 0)
        self.assertLess(row["hidden_gain"], 0)
        self.assertEqual(row["worsened"], 1)

    def test_query_blind_control(self):
        state = fit(blocks(self.support))
        for action in ACTIONS:
            x = draw(state, action, [[0, 1]], 0)
            y = draw(state, action, [[2, 1]], 0)
            self.assertEqual(x.shape, (8, 2))
            if action.endswith("/all"):
                np.testing.assert_array_equal(x, y)
            else:
                self.assertFalse(np.array_equal(x, y))
