"""Controls for the exploratory design audit. No model calls or measured data."""

import unittest

try:
    import anndata
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from tools.audit_paired_plan import criteria, draw_losses, report, rotate
    from evaluation.mmd import mmd2


@unittest.skipIf(np is None, "Install alpha/requirements.txt")
class PairedPlanTests(unittest.TestCase):
    def test_assignment_and_both_target_gains_are_required(self):
        self.assertEqual(criteria(.1, .6, .5, .2, .4, .4)["passed"], 1)
        self.assertEqual(criteria(.1, .6, .5, .4, .4, .4)["passed"], 0)
        self.assertEqual(criteria(.1, .6, .5, .5, .4, .4)["passed"], 0)
        self.assertEqual(criteria(.1, .2, .1, .2, .4, .4)["passed"], 0)
        self.assertEqual(criteria(.1, .2, .1, .2 - 1e-13, .4, .4)["passed"], 0)
        self.assertEqual(criteria(.5, .2, .1, .6, .4, .4)["reversed"], 1)

    def test_use_paired_draws_before_averaging(self):
        x, y = np.array([.1, .5]), np.array([.5, .1])
        self.assertEqual(criteria(x, y, y, x, .6, .6)["passed"], .5)
        z = np.arange(16).reshape(8, 2)
        first, second = draw_losses(z, z, z + 2, 1., "test")
        np.testing.assert_allclose(first, 0, atol=1e-12)
        np.testing.assert_allclose(second, mmd2(z, z + 2, 1.))

    def test_group_weights(self):
        rows = []
        for direction, donor, wins in [("a", 1, [1, 1]), ("a", 2, [0]), ("b", 3, [0])]:
            for win in wins:
                rows.append(dict(arm="x", direction=direction, donor=donor, control="y",
                                 eligible=True, match=win, both=win, passed=win, reversed=0))
        self.assertEqual(report(rows).iloc[0].passed, 25)

    def test_rotation_deduplicates_receiver_and_excludes_self(self):
        donors = list(range(3)) * 17
        reciprocal = {}
        pairs = []
        for i in range(3):
            pair = []
            for label in "xy":
                pair.append(dict(B=[i], D=[i + 3], target=label, giver="m", receiver="h"))
                reciprocal["h", "m", (i,), label] = {tuple(range(i + 3, 51, 3))}
            pairs.append(pair)
        rotated = rotate(pairs + [pairs[0]], reciprocal, donors)
        self.assertEqual(len(rotated), 3)
        for (receiver,), queries in rotated.items():
            self.assertNotEqual(receiver, donors[queries[0][0]])
        with self.assertRaises(ValueError):
            rotate(pairs[:2], reciprocal, donors)
