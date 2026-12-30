"""Offline M2 panel and target exchange checks on invented counts."""

from dataclasses import replace
import json
import unittest

try:
    import numpy
    import scipy
except ImportError:
    scipy = None

if scipy is not None:
    from evaluation.mmd import bandwidth, mmd2
    from evaluation.receiver_sensitivity import Comparison, LockedPair, PanelRun, summarize, synthetic_demo


def fixture(key="private-case", intended="private-i"):
    donors = (intended, "private-a", "private-t")
    runs = []
    for source in donors:
        features = tuple(f"{source}-{j}" for j in range(64))
        matrices = ([[1] * 64] * 8, [[4] * 64] * 8)
        ref = LockedPair(key, source, intended, features, ("X", "Y"), matrices)
        other = replace(ref, receiver=donors[1], matrices=matrices[::-1])
        runs.append(PanelRun([[i % 5] * 64 for i in range(32)], ref, ref, other))
    return Comparison(key, *donors, tuple(runs))


@unittest.skipIf(scipy is None, "Install alpha/requirements.txt for MMD² checks")
class ReceiverSensitivityTests(unittest.TestCase):
    def test_panel_reversal_and_independent_source(self):
        output = synthetic_demo()
        self.assertEqual(output["complete_cases"], 3)
        self.assertEqual(output["cases_with_panel_sign_reversal"], 3)
        self.assertTrue(output["panel_sign_reversal"])
        effects = output["by_panel_source"]
        self.assertGreater(effects["intended"]["delta"], 0)
        self.assertLess(effects["alternate"]["delta"], 0)
        self.assertEqual(effects["third"]["delta"], 0)
        self.assertAlmostEqual(output["balanced"]["delta"], 0)
        self.assertEqual(output["donor_specific_claim"], "withheld")

    def test_same_intended_scale_and_reversed_assignment(self):
        case = fixture()
        run = case.runs[0]
        x, y = run.references.matrices
        expected = mmd2(x, y, bandwidth(run.B))
        output = summarize([case])
        self.assertNotIn("private", json.dumps(output, allow_nan=False))
        effects = output["balanced"]
        self.assertGreater(expected, 0)
        for key in ("delta_x", "delta_y", "delta", "target_sensitive"):
            self.assertAlmostEqual(effects[key], expected)
        self.assertAlmostEqual(effects["reversed_delta"], -expected)
        self.assertTrue(effects["target_sign_reversal"])
        self.assertAlmostEqual(effects["shared"], 0)

    def test_shared_component_and_equal_receiver_weights(self):
        def constant(case, swapped_value):
            runs = []
            for run in case.runs:
                ref = replace(run.references, matrices=([[1] * 64] * 8,) * 2)
                other = replace(run.swapped, matrices=([[swapped_value] * 64] * 8,) * 2)
                runs.append(replace(run, references=ref, matched=ref, swapped=other))
            return replace(case, runs=runs)

        a = constant(fixture("a"), 4)
        repeat = constant(fixture("b"), 4)
        b = constant(fixture("c", "other"), 1)
        self.assertEqual(summarize([b])["balanced"]["delta"], 0)
        result = summarize([a, repeat, b])["balanced"]
        self.assertGreater(result["shared"], 0)
        self.assertAlmostEqual(result["shared"], summarize([a])["balanced"]["delta"] / 2)
        self.assertEqual(result["target_sensitive"], 0)

    def test_identical_coverage_or_no_estimate(self):
        case = fixture()
        run = case.runs[2]
        invalid = replace(run.swapped, matrices=(None, run.swapped.matrices[1]))
        for tail in ((), (replace(run, matched=None),), (replace(run, swapped=invalid),)):
            broken = replace(case, runs=case.runs[:2] + tail)
            result = summarize([broken])
            self.assertIsNone(result["balanced"])
            self.assertIsNone(result["panel_sign_reversal"])
            self.assertEqual(result["available_cases"], {"intended": 1, "alternate": 1, "third": 0})
            valid = fixture("ok")
            result = summarize([broken, valid])
            self.assertEqual((result["assigned_cases"], result["incomplete_cases"]), (2, 1))
            self.assertEqual(result["by_panel_source"], summarize([valid])["by_panel_source"])

    def test_reject_mixed_locks_panels_and_donors(self):
        case = fixture()
        run = case.runs[0]
        for change in (dict(case="other"), dict(receiver=case.intended),
                       dict(source=case.third), dict(features=run.swapped.features[::-1]),
                       dict(targets=("Y", "X"))):
            bad = replace(run, swapped=replace(run.swapped, **change))
            with self.assertRaises(ValueError):
                summarize([replace(case, runs=(bad,))])
        for roster in ([case, case], [replace(case, third=case.alternate)],
                       [replace(case, alternate=case.intended)], [replace(case, runs=(run, run))]):
            with self.assertRaises(ValueError):
                summarize(roster)
