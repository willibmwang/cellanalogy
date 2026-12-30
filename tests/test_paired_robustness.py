"""Cross-check the diagnostic rules against exhaustive sampling and the frozen grader."""

from copy import deepcopy
from itertools import combinations
import json
from statistics import fmean
import unittest

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    import numpy as np

    from alpha.episodes import SEED
    from evaluation import paired_score
    from evaluation.mmd import bandwidth, mmd2
    from evaluation.paired_robustness import (
        CONTROL_SEEDS, REFERENCE_SEEDS, RULES, _model_comparison, _summary, audit,
        compare, expected_b_loss, reference_losses,
    )
    from evaluation.worker import predict
    from test_paired_score import fixture
    from tools.paired_robustness import synthetic


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class RobustnessTests(unittest.TestCase):
    def test_expectation_matches_every_subset_including_duplicate_profiles(self):
        b = [[i % 4, i % 3, 1] for i in range(9)] + [[0, 0, 1]]
        target = [[i // 3, 1, i % 3] for i in range(8)]
        for rows in (b, b[:8], [b[0]] * 10):
            sigma = bandwidth(rows)
            exact = expected_b_loss(rows, target, sigma)
            exhaustive = fmean(mmd2(draw, target, sigma) for draw in combinations(rows, 8))
            self.assertAlmostEqual(exact, exhaustive, places=13)
        with self.assertRaises(ValueError):
            expected_b_loss(b[:7], target, 1)

    def test_shared_reference_and_separate_streams(self):
        self.assertEqual(len({SEED, *REFERENCE_SEEDS, *CONTROL_SEEDS}), 201)
        b = [[i % 4, i % 3] for i in range(32)]
        support = dict(B=b, output_shape=[8, 2])
        refs = [b[:8], b[8:16]]
        sigma = bandwidth(b)

        def losses(seed):
            draw = predict(support, "resample-b", seed)
            return [mmd2(draw, ref, sigma) for ref in refs]

        thresholds = reference_losses(support, refs, sigma, losses(SEED))
        np.testing.assert_array_equal(thresholds[0], losses(SEED))
        np.testing.assert_array_equal(thresholds[3:], [losses(s) for s in REFERENCE_SEEDS])
        np.testing.assert_allclose(thresholds[1], thresholds[3:].mean(axis=0))

    def test_matching_does_not_imply_passing_and_means_do_not_vote(self):
        # Only the final quarter of seeds allow Y to beat B. The mean loss favors Y.
        thresholds = np.array([[.3, .15], [.3, .3], [.3, .3]] +
                              [[.3, .1]] * 75 + [[.3, .9]] * 25)
        right = [[.1, .6], [.5, .2]]
        tie = [[.1, .2], [.1, .2]]
        s = _summary([compare([right, right[::-1], tie, None], thresholds)])
        self.assertEqual((s["attempts"], s["complete"], s["strict_matches"]), (4, 3, 1))
        self.assertEqual((s["matched_but_lost_to_b"], s["assignment_pct_complete"]), (1, 50))
        self.assertEqual(s["pass_pct"], dict(zip(RULES, [0, 25, 25])))
        self.assertEqual((s["reversed_pass_pct"]["exact_mean"], s["exact_net_pass_pp"]), (25, 0))
        changing = s["sensitivity"]
        self.assertEqual((changing["comparisons"], changing["fail_to_pass"]), (400, 25))
        self.assertEqual((changing["mean_pass_pct"], changing["flip_pct"]), (6.25, 6.25))
        self.assertEqual((changing["attempts_ever_flipped"], changing["pass_to_fail"]), (1, 0))

    def test_frozen_grader_ties_missing_and_strict_boundary(self):
        thresholds = np.tile([1e-12, .3], (103, 1))
        for costs in (None, [[0, .6], [.5, .2]], [[0, .6], [.5, .3]],
                      [[0, 1e-12], [1e-12, 0]], [[.1, .2], [.1, .2]]):
            for bx in (1e-12, 2e-12, .2):
                thresholds[:, 0] = bx
                x, y = costs or (None, None)
                frozen = paired_score._outcome(x, y, thresholds[0])
                row = compare([costs], thresholds)
                self.assertEqual(row["strict"], frozen["match"])
                self.assertEqual(row["beats_both"], frozen["both"])
                self.assertEqual(row["reversed"].tolist(), [frozen["reversed"]] * 3)
                self.assertEqual(row["passed"].tolist(), [frozen["passed"]] * 3)

    def test_reject_changed_roster_reference_or_each_original_verdict(self):
        reader, pairs, answers = fixture()
        result = paired_score.score(reader, pairs, answers)
        row = result["rows"][0]
        thresholds = np.tile([t["resample_b_mmd2"] for t in row["targets"]], (103, 1))
        changed = deepcopy(result)
        changed["rows"][0]["targets"].reverse()
        with self.assertRaisesRegex(ValueError, "roster"):
            audit(reader, pairs, [{"toy": changed}])
        with self.assertRaisesRegex(ValueError, "reference"):
            _model_comparison([row], thresholds + .1)
        # Swapping two verdicts keeps the aggregate count but corrupts both attempts.
        missing = paired_score.score(reader, pairs, {})["rows"][0]
        with self.assertRaisesRegex(ValueError, "verdicts"):
            _model_comparison([dict(row, passed=0), dict(missing, passed=1)], thresholds)

    def test_three_trials_all_arms_including_ineligible_model(self):
        reader, pairs, answers = fixture()
        ok = paired_score.score(reader, pairs, answers)
        del answers[pairs[0].keys[0]]
        missing = paired_score.score(reader, pairs, answers)
        trials = [dict(first=ok, tied=ok, partial=r) for r in (ok, missing, ok)]
        report = audit(reader, pairs, trials)
        self.assertEqual(report["trials"], 3)
        models = report["models"]
        for name in ("first", "tied"):
            self.assertEqual(models[name]["diagnostic_rank"]["seed_range"], [1, 1])
        partial = models["partial"]
        self.assertIsNone(partial["diagnostic_rank"])
        self.assertEqual(partial["overall"]["attempts"], 9)
        self.assertEqual(partial["arms"][pairs[0].arm]["complete"], 2)
        self.assertAlmostEqual(partial["overall"]["pass_pct"]["original"], 800 / 9)
        self.assertNotIn("request_sha256", json.dumps(report, allow_nan=False))
        # On this fixture C is a perfect copy. The human arm must flag the tie.
        checks = report["control_separation"]
        for rule in RULES:
            self.assertFalse(checks["human-human"][rule]["separated"])
            self.assertEqual(checks["human-human"][rule]["real_advantage_pp"]["copy-c"], 0)
            self.assertTrue(checks["animal-human"][rule]["separated"])
            self.assertNotIn("copy-c", checks["cross-assay"][rule]["real_advantage_pp"])

    def test_demo_reports_rank_movement_and_anchor_reversals(self):
        report = synthetic()
        controls = report["controls"]
        self.assertEqual(controls["shared_stratified_b"]["overall"]["assignment_ties"], 100)
        self.assertGreater(controls["stratified_b"]["overall"]["pass_pct"]["original"], 0)
        self.assertEqual(controls["shuffled_abc"]["overall"]["exact_forecast_exchanges"], 100)
        toy = report["models"]["borderline"]
        self.assertEqual(toy["diagnostic_rank"]["seed_range"], [1, 2])
        self.assertTrue(report["receiver"]["panel_sign_reversal"])
        self.assertIsNone(report["models"]["missing"]["diagnostic_rank"])

    def test_controls_only_has_no_model_ranks(self):
        reader, pairs, _ = fixture()
        report = audit(reader, pairs[:1])
        self.assertEqual((report["trials"], report["models"]), (0, {}))
        with self.assertRaises(ValueError):
            audit(reader, pairs, [])
