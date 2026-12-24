import tempfile
import unittest
from pathlib import Path

try:
    import pandas as pd
    from evaluation.analysis import interval, margins, read_scores, endpoints, task_means, COLUMNS
    from evaluation.study import release_table
except ImportError:
    pd = None


@unittest.skipIf(pd is None, "Requires alpha dependencies")
class AnalysisTests(unittest.TestCase):
    def setUp(self):
        rows = []
        for model, loss in [("a", 0.1), ("b", 0.2)]:
            for d in range(6):
                data = {k: 1 for k in COLUMNS}
                data.update(
                    model=model,
                    mmd2=loss,
                    donor=d,
                    giver_donor=20 + d,
                    target="t",
                    family="f",
                    direction="xy",
                    template="x",
                    task=str(d),
                    tissue="lung",
                    real_draws=10,
                    real_mmd2=0.1,
                    mmd2_on_real_subset=loss,
                    margin_delta=loss - 0.11,
                )
                rows.append(data)
        self.frame = pd.DataFrame(rows)

    def test_one_sided(self):
        self.assertEqual(interval([-0.15] * 5, "one", 1)["decision"], "descriptive")
        result = interval([0] * 6, "one", 1)
        self.assertEqual(result["decision"], "inconclusive")
        a = task_means(self.frame)
        result = margins(a).set_index("model")
        self.assertEqual(result.loc["a", "decision"], "within-margin")
        self.assertEqual(result.loc["b", "decision"], "inconclusive")
        self.assertEqual(result.loc["a", "tests"], 2)

    def test_recheck_after_missing_rows(self):
        self.frame.loc[:3, ["valid", "mmd2"]] = [0, float("nan")]
        t = task_means(self.frame)
        self.assertEqual(t["rank"].isna().sum(), 4)
        ni = margins(t).set_index("model")
        self.assertEqual(ni.loc["a", "decision"], "incomplete")
        self.assertEqual(ni.loc["a", "evaluated"], 0)
        board = endpoints(t)[-1].set_index("model")
        self.assertTrue(pd.isna(board.loc["a", "rank"]))
        self.assertEqual(board.loc["b", "rank"], 1)
        self.assertGreater(board.loc["a", "worst_case"], 1)

    def test_equal_repeats(self):
        extra = self.frame.query("model=='a'").copy()
        extra.mmd2 = 0.4
        t = task_means(pd.concat([self.frame, extra]))
        self.assertEqual(len(t), 12)
        self.assertTrue(t.loc[t.model == "a", "rank"].eq(2).all())

    def test_private_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                release_table(Path(tmp) / "oops.csv", self.frame)
