"""Tie-aware ranking contrasts using only synthetic aggregate model summaries."""

from copy import deepcopy
import json
import unittest

from evaluation.rank_stability import rank_stability


def model(original, mean, margins=(-1.5, 2.0)):
    return dict(
        eligible_for_rank=True,
        diagnostic_rank=dict(original=original, mean_100=mean, exact_mean=1),
        overall=dict(gain_over_stratified_b_pp=dict(
            original=margins[0], mean_100=margins[1], exact_mean=99.0,
        )),
    )


class RankStabilityTests(unittest.TestCase):
    def test_ineligible_excluded_without_reranking_or_mutating(self):
        models = dict(a=model(1, 1), b=model(2, 2), missing=dict(eligible_for_rank=False))
        before = deepcopy(models)
        report = rank_stability(models)
        self.assertEqual(models, before)
        self.assertEqual(report["status"], "ok")
        self.assertEqual((report["eligible_models"], report["excluded_models"]), (2, 1))
        self.assertEqual(set(report["models"]), {"a", "b"})
        self.assertEqual(report["changed_ranks"], 0)
        self.assertEqual(report["pairwise"]["concordant"], 1)
        self.assertEqual(report["kendall_tau_b"], 1)
        for row in report["models"].values():
            self.assertEqual(row["gain_over_stratified_b_pp"], dict(original=-1.5, mean_100=2))
        report["models"]["a"]["gain_over_stratified_b_pp"]["original"] = 9
        self.assertEqual(models, before)

    def test_strict_reversal_and_signed_shifts(self):
        report = rank_stability(dict(a=model(1, 3), b=model(2, 2), c=model(3, 1)))
        self.assertEqual(report["pairwise"]["reversals"], 3)
        self.assertEqual(report["changed_ranks"], 2)
        self.assertEqual(report["max_abs_rank_shift"], 2)
        self.assertEqual(report["models"]["a"]["rank_shift"], 2)
        self.assertEqual(report["models"]["c"]["rank_shift"], -2)
        self.assertEqual(report["kendall_tau_b"], -1)

    def test_tie_formation_and_breaking_are_distinct_from_reversal(self):
        models = dict(a=model(1.0, 1.0), b=model(1.0, 2.0), c=model(3.0, 2.0))
        report = rank_stability(models)
        self.assertEqual(report["pairwise"], dict(total=3, concordant=1, reversals=0,
                                                 ties_formed=1, ties_broken=1, ties_both=0))
        self.assertEqual(report["kendall_tau_b"], 0.5)
        self.assertEqual(report, rank_stability(dict(reversed(models.items()))))

    def test_persistent_ties_and_asymmetric_tau_denominator(self):
        models = dict(a=model(1, 1), b=model(1, 1), c=model(3, 3), d=model(4, 3))
        report = rank_stability(models)
        self.assertEqual(report["pairwise"], dict(total=6, concordant=4, reversals=0,
                                                 ties_formed=1, ties_broken=0, ties_both=1))
        self.assertAlmostEqual(report["kendall_tau_b"], 4 / (5 * 4) ** 0.5)

    def test_undefined_tau_is_json_null(self):
        for b in (model(1, 1), model(1, 2), model(2, 1)):
            report = rank_stability(dict(a=model(1, 1), b=b))
            self.assertEqual(report["status"], "ok")
            self.assertIsNone(report["kendall_tau_b"])
            json.dumps(report, allow_nan=False)

    def test_insufficient_panel(self):
        for models in ({}, dict(a=model(1, 1), b=dict(eligible_for_rank=False))):
            report = rank_stability(models)
            self.assertEqual(report["status"], "insufficient")
            self.assertEqual(report["pairwise"]["total"], 0)
            self.assertIsNone(report["kendall_tau_b"])

    def test_reject_missing_ranks_and_invalid_stratified_margins(self):
        missing = model(1, 1)
        del missing["overall"]["gain_over_stratified_b_pp"]
        for bad in (missing, model(0, 1), model(1, None), model(1.5, 1),
                    model(1, 1, (float("nan"), 0)), model(1, 1, (0, None))):
            with self.assertRaises(ValueError):
                rank_stability(dict(a=bad))
