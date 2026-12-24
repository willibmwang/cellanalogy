import unittest
from types import SimpleNamespace

try:
    import numpy as np
    import pandas as pd
    from evaluation.mmd import bandwidth, estimates, mmd2, real_redraws
    from evaluation.calibration import draw_indices, eligible, pools
    from evaluation.splits import partition
except ImportError:
    np = None


@unittest.skipIf(np is None, "Requires alpha dependencies")
class MMDTests(unittest.TestCase):
    def test_kernel(self):
        x = np.array([[0], [1]])
        y = np.array([[1], [0]])
        self.assertAlmostEqual(bandwidth(y), np.log(2))
        self.assertEqual(bandwidth(np.zeros((32, 2))), 1)
        v, u = estimates(x, y, 1)
        self.assertEqual(v, 0)
        self.assertLess(u, 0)
        a, b = np.zeros((8, 3)), np.ones((8, 3))
        truth = 2 * (1 - np.exp(-3 * np.log(2) ** 2 / (2 * np.square([0.5, 1.0, 2.0]))).mean())
        self.assertAlmostEqual(mmd2(a, b, 1), truth)
        self.assertAlmostEqual(mmd2(b, a, 1), truth)
        for wrong in (np.nan, np.inf, 0, -1):
            with self.assertRaises(ValueError):
                mmd2(x, y, wrong)

    def test_draws(self):
        for n, count in [(8, 1), (9, 9), (10, 45), (11, 100), (60, 100)]:
            draws = draw_indices(n, "same")
            self.assertEqual(len(set(map(tuple, draws))), count)
            np.testing.assert_array_equal(draws, draw_indices(n, "same"))
            m = np.arange(n * 2).reshape(n, 2)
            y = np.ones((8, 2))
            np.testing.assert_allclose(real_redraws(m, y, draws, 2), [mmd2(m[i], y, 2) for i in draws])
        with self.assertRaises(ValueError):
            real_redraws(m, y, [[0] * 8], 2)

    def test_quota_rechecked_after_filter(self):
        tasks = [
            dict(
                id=str(i),
                giver="x",
                receiver="y",
                modalities=["rna", "rna"],
                anchors=["a", "b", "c"],
                target="d",
                A=[i],
                B=[i + 3],
                C=[i + 6],
                D=[i + 9],
            )
            for i in range(3)
        ]
        obs = pd.DataFrame(
            dict(source="y", donor="1", unit="a", cell_type="d", partition="context"), index=range(20)
        )
        spare = pools(SimpleNamespace(data=SimpleNamespace(obs=obs)), tasks)
        self.assertEqual(spare[9], list(range(12, 20)))
        self.assertEqual(eligible(tasks, spare, list(range(20))), {"0", "1", "2"})
        self.assertFalse(eligible(tasks, spare, [0] * 20))
        spare[9] = list(range(7))
        self.assertFalse(eligible(tasks, spare, list(range(20))))

    def test_disjoint_folds(self):
        obs = pd.DataFrame(
            dict(
                source=["x", "y"] * 6,
                donor=list(range(12)),
                tissue=["lung"] * 6 + ["prostate gland"] * 6,
            )
        )
        tasks = [
            dict(
                id=str(i),
                giver="x",
                receiver="y",
                modalities=["rna", "rna"],
                anchors=["a", "b", "c"],
                target="d",
                A=[i],
                B=[i + 1],
            )
            for i in range(0, 12, 2)
        ]
        reader = SimpleNamespace(data=SimpleNamespace(obs=obs))
        parts = partition(reader, tasks, "lung")
        self.assertEqual(parts["test"], tasks[:3])
        self.assertEqual(parts["dev"], tasks[3:])
        obs.loc[6, "donor"] = 0
        with self.assertRaises(ValueError):
            partition(reader, tasks, "lung")
