"""Synthetic tests for the independent M1 Copy-C control summary."""

import unittest

try:
    import anndata
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from evaluation.paired_score import _outcome
    from tools.mts_minjun_controls import (
        FIRST_EIGHT, HUMAN, SHARED_COPY, first_eight, summarize,
    )


@unittest.skipIf(np is None, "Install alpha/requirements.txt for Copy-C checks")
class CopyControlTests(unittest.TestCase):
    def test_first_eight_preserves_source_order(self):
        query = list(reversed(range(16)))
        self.assertEqual(first_eight(query), query[:8])
        with self.assertRaises(ValueError):
            first_eight(query[:7])

    def test_identical_predictions_tie_and_one_sided_win_fails(self):
        self.assertEqual(_outcome((0.1, 0.6), (0.1, 0.6), (0.7, 0.7))["passed"], 0)
        self.assertEqual(_outcome((0.1, 0.6), (0.5, 0.2), (0.3, 0.15))["passed"], 0)
        self.assertEqual(_outcome((0.1, 0.6), (0.5, 0.2), (0.3, 0.3))["passed"], 1)
        self.assertEqual(_outcome((0.5, 0.2), (0.1, 0.6), (0.3, 0.3))["reversed"], 1)

    def test_sampled_passes_are_counted_before_averaging(self):
        x = (np.array([0.1, 0.4]), np.array([0.9, 0.9]))
        y = (np.array([0.9, 0.9]), np.array([0.1, 0.4]))
        baseline = (0.3, 0.3)
        self.assertEqual(_outcome(x, y, baseline)["passed"], 0.5)
        self.assertEqual(_outcome(tuple(map(np.mean, x)), tuple(map(np.mean, y)),
                                  baseline)["passed"], 1)

    def test_mixed_control_and_both_weightings(self):
        roster = {HUMAN: [1, 2, 3], "animal-human": [4], "cross-assay": [5]}
        rows = []
        for arm, numbers in roster.items():
            for pair in numbers:
                methods = {"resample-b": 0, "independent-b": 0.25, "real": 1}
                if arm == HUMAN:
                    methods.update({
                        "copy-c": 0.75 if pair < 3 else 0,
                        FIRST_EIGHT: int(pair == 1),
                        SHARED_COPY: 0,
                    })
                for method, passed in methods.items():
                    rows.append(dict(arm=arm, direction=arm, donor=1 if pair < 3 else 2,
                                     pair=pair, control=method, passed=passed, reversed=0))
        result = summarize(rows, roster)
        human = result["arms"][HUMAN]["copy-c"]
        self.assertEqual(human["task_proportional_pass_pct"], 50)
        self.assertEqual(human["balanced_pass_pct"], 37.5)
        self.assertEqual(result["first_eight_human_passes"], 1)
        self.assertEqual(result["mixed"]["task_proportional_pass_pct"], 40)
        self.assertAlmostEqual(result["mixed"]["balanced_by_arm_pair_share_pass_pct"], 32.5)
        with self.assertRaisesRegex(ValueError, "Incomplete or duplicate"):
            summarize([*rows, rows[0]], roster)
        with self.assertRaisesRegex(ValueError, "Incomplete or duplicate"):
            summarize(rows[1:], roster)
