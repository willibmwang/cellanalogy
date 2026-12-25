"""Aggregate calculations on synthetic paired predictions."""

import json
import unittest

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from evaluation.paired_report import scorecard


def pair(number, passed, *, donor=1, arm="animal-human", losses=(0.1, 0.2)):
    targets = [
        dict(
            request_sha256=f"fake-request-{number}-{side}",
            valid=x is not None,
            status="ok" if x is not None else "refusal",
            mmd2=x,
            within_10pct=x is not None and x <= 0.1,
        )
        for side, x in enumerate(losses)
    ]
    return dict(
        pair=number, direction="same", donor=donor, arm=arm, passed=passed,
        targets=targets, valid=all(t["valid"] for t in targets),
    )


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class ScorecardTests(unittest.TestCase):
    def test_task_share_and_equal_pair_rates_differ(self):
        rows = [pair(i, True) for i in range(3)]
        rows.extend([pair(3, False, donor=2), pair(4, False, arm="human-human")])
        report = scorecard([{"a": {"rows": rows}}])
        self.assertEqual(report["trials"], 1)
        self.assertNotIn("fake-request", json.dumps(report, allow_nan=False))
        result = report["models"]["a"]
        self.assertEqual(result["overall"]["pass_pct"], 60)
        # Four of five pairs in animal-human, 50% after balancing its two donors.
        self.assertEqual(result["overall"]["donor_balanced_pass_pct"], 40)
        self.assertEqual(result["arms"]["animal-human"]["pass_pct"], 75)

    def test_all_attempts_count_and_intersection_is_trial_specific(self):
        trials = [
            {"a": {"rows": [pair(1, True, losses=(0.1, 0.9))]},
             "b": {"rows": [pair(1, False, losses=(0.1, None))]}},
            {"a": {"rows": [pair(1, False, losses=(0.9, 0.3))]},
             "b": {"rows": [pair(1, False, losses=(None, 0.5))]}},
            {"a": {"rows": [pair(1, False)]},
             "b": {"rows": [pair(1, False, losses=(None, None))]}},
        ]
        result = scorecard(trials)["models"]
        a, b = [r["overall"] for r in result.values()]
        self.assertEqual(result["a"]["trial_pass_pct"], [100, 0, 0])
        self.assertAlmostEqual(a["pass_pct"], 100 / 3)
        self.assertAlmostEqual(a["donor_balanced_pass_pct"], 100 / 3)
        self.assertEqual(a["shared_valid_generations"], 2)
        self.assertAlmostEqual(a["mean_mmd2_shared"], 0.2)
        self.assertAlmostEqual(b["mean_mmd2_valid"], 0.3)
        self.assertEqual(b["valid_pairs"], 0)
        self.assertEqual(b["outcomes"]["refusal"], 4)
        self.assertAlmostEqual(b["validity_pct"], 100 / 3)
        self.assertAlmostEqual(b["within_10pct_rate"], 100 / 6)
        self.assertFalse(b["eligible_for_rank"])

    def test_all_invalid_and_coverage_gate_per_arm_and_direction(self):
        rows = [pair(i, True) for i in range(19)]
        rows.append(pair(19, False, arm="human-human", losses=(None, None)))
        s = scorecard([{"a": {"rows": rows}}])["models"]["a"]
        self.assertEqual(s["overall"]["validity_pct"], 95)
        self.assertFalse(s["overall"]["eligible_for_rank"])
        self.assertIsNone(s["arms"]["human-human"]["mean_mmd2_valid"])
        self.assertIsNone(s["arms"]["human-human"]["mean_mmd2_shared"])
        self.assertEqual(s["arms"]["human-human"]["within_10pct_rate"], 0)

    def test_mismatched_trials_rejected(self):
        a = {"a": {"rows": [pair(1, True)]}}
        for trials in (
            [a, a], [a, a, {"b": a["a"]}], [a, a, {"a": {"rows": [pair(2, True)]}}],
            [{"a": {"rows": [pair(1, True), pair(1, True)]}}],
        ):
            with self.assertRaises(ValueError):
                scorecard(trials)
