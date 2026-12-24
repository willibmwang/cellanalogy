import unittest

try:
    import pandas as pd
    from evaluation.percentage import summarize
except ImportError:
    pd = None


@unittest.skipIf(pd is None, "Requires alpha dependencies")
class PercentageTests(unittest.TestCase):
    @staticmethod
    def frame():
        # Direction one averages two donors. The second has two tasks and one missing answer.
        return pd.DataFrame(
            [
                dict(
                    model="a",
                    family="animal-human",
                    target="t",
                    task=task,
                    direction=d,
                    donor=person,
                    real_draws=draws,
                    valid=int(loss is not None),
                    mmd2=loss,
                    real_mmd2=0.10,
                )
                for task, d, person, loss, draws in [
                    ("a", "one", 1, 0.11, 100),
                    ("b", "one", 2, 0.1, 1),
                    ("c", "one", 2, None, 100),
                    ("d", "two", 3, 0.12, 9),
                    ("e", "two", 3, 0.01, 0),
                ]
            ]
        )

    def test_weighting_boundary_missing_and_ineligible(self):
        row = summarize(self.frame()).iloc[0]
        self.assertEqual(row.eligible_tasks, 4)
        self.assertEqual(row.within_tolerance, 2)
        self.assertEqual(row.valid_attempts, 3)
        self.assertAlmostEqual(row.score_out_of_100, 37.5)

    def test_repeats_and_no_reference(self):
        a = self.frame()
        row = summarize(pd.concat([a, a])).iloc[0]
        self.assertEqual(row.eligible_tasks, 4)
        self.assertEqual(row.eligible_attempts, 8)
        self.assertAlmostEqual(row.score_out_of_100, 37.5)
        with self.assertRaises(ValueError):
            summarize(a.assign(real_draws=0))
        with self.assertRaises(ValueError):
            summarize(a.assign(real_mmd2=float("nan")))
