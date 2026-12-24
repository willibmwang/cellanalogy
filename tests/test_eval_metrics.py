"""Analytic fixtures for the unordered population scorer."""

import math
import unittest

try:
    import numpy as np
    import scipy
except ImportError:
    np = None

if np is not None:
    from evaluation.metrics import energy, metrics, validate


@unittest.skipIf(np is None, "Install alpha/requirements.txt first")
class MetricTests(unittest.TestCase):
    def test_transport(self):
        values = [[0, 2**31 - 1]] * 8
        counts = validate(values, 2)
        self.assertEqual(counts.dtype, np.float64)
        np.testing.assert_array_equal(counts, values)
        invalid = [
            None,
            tuple(values),
            counts,
            values[:7],
            values + [[0, 0]],
            [(0, 0)] * 8,
            values[:7] + [[0]],
            [[0, 1, 2]] * 8,
        ]
        for value in [False, True, 1.0, -1, 2**31, None, "0", np.int64(1), [], math.nan, math.inf]:
            invalid.append(values[:7] + [[0, value]])
        for item in invalid:
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate(item, 2)
        with self.assertRaises(ValueError):
            validate([[]] * 8, 0)

    def test_permutation_and_symmetry(self):
        rng = np.random.default_rng(3)
        x = rng.integers(0, 11, (8, 64))
        y = rng.integers(0, 81, (8, 64))
        scores = metrics(x, y)
        self.assertEqual(scores, metrics(rng.permutation(x), rng.permutation(y)))
        self.assertEqual(scores["energy"], energy(y, x))
        self.assertTrue(all(type(s) is float for s in scores.values()))
        perfect = metrics(x, rng.permutation(x))
        self.assertEqual(perfect.pop("unique_fraction"), 1.0)
        self.assertTrue(all(s == 0 for s in perfect.values()))

    def test_zero_ties(self):
        z = np.zeros((8, 16))
        self.assertEqual(
            metrics(z, z),
            dict(
                energy=0.0,
                pooled_rmse=0.0,
                detection_mae=0.0,
                spread_error=0.0,
                depth_error=0.0,
                unique_fraction=1 / 8,
                zero_fraction=1.0,
            ),
        )

    def test_collapse_preserves_mean_but_loses_variation(self):
        x = np.ones((8, 2))
        y = np.array([[0, 0], [2, 2]] * 4)
        s = metrics(x, y)
        self.assertEqual(s["pooled_rmse"], 0.0)
        self.assertEqual(s["detection_mae"], 0.5)
        self.assertAlmostEqual(s["energy"], math.log(3) / 2)
        self.assertAlmostEqual(s["spread_error"], 4 * math.log(3) / 7)
        self.assertAlmostEqual(s["depth_error"], math.log(3) - math.log(5) / 2)
        self.assertEqual(s["unique_fraction"], 1 / 8)
        self.assertEqual(metrics(y, x)["zero_fraction"], 0.5)

    def test_feature_scale(self):
        x = np.array([[3, 0]] * 8)
        y = np.zeros_like(x)
        s = metrics(x, y)
        self.assertAlmostEqual(s["energy"], 2 * math.log(4) / math.sqrt(2))
        self.assertAlmostEqual(s["pooled_rmse"], math.log(4) / math.sqrt(2))

    def test_invalid_matrices(self):
        x = np.ones((8, 2))
        for y in (x[:, 0], x[:7], x[:, :1], -x, x * math.inf, x * math.nan):
            with self.subTest(y=y), self.assertRaises(ValueError):
                metrics(x, y)
        with self.assertRaises(ValueError):
            energy(x[:, :0], x[:, :0])
