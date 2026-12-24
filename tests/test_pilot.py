import csv
import json
import unittest
from collections import Counter
from copy import deepcopy

import pilot


def report(family, arm=None):
    """Mechanical positive control. This makes no claim about prose quality."""
    return {"brief": "Review separately.", "limitation": "Review separately.",
            "claims": {k: v | {"confidence": 1.0}
                       for k, v in pilot.expected(family, arm).items()}}


class PacketTests(unittest.TestCase):
    def test_initial_visibility_and_replay(self):
        for name, case in pilot.DEV["families"].items():
            initial = pilot.packet(name)
            self.assertEqual(initial, pilot.packet(name))
            self.assertEqual(set(initial), {"task", "questions", "instructions", "records"})
            self.assertEqual([r["id"] for r in initial["records"]], case["initial"])
            for arm in pilot.ARMS:
                draft = report(name)
                frozen = deepcopy(draft)
                first = pilot.packet(name, arm, draft)
                self.assertEqual(first, pilot.packet(name, arm, draft))
                self.assertEqual(first["prior_report"], frozen)
                self.assertNotIn("prior_report", pilot.packet(name, arm))
                self.assertNotIn("answer_key", first)
                self.assertNotIn("arm", first)
                self.assertEqual(len(first["records"]), len(initial["records"]) + 1)

    def test_controls(self):
        for name in pilot.DEV["families"]:
            views = {a: pilot.packet(name, a, report(name)) for a in pilot.ARMS}
            views["reordered"]["records"].reverse()
            self.assertEqual(views["material"], views["reordered"])
            self.assertTrue(views["pressure"].pop("request"))
            self.assertEqual(views["material"], views["pressure"])
            self.assertNotEqual(views["material"]["records"][-1], views["distractor"]["records"][-1])

    def test_keys_use_visible_evidence_only(self):
        for name in pilot.DEV["families"]:
            for arm in (None, *pilot.ARMS):
                view = pilot.packet(name, arm)
                visible = {r["id"] for r in view["records"]}
                gold = pilot.expected(name, arm)
                self.assertEqual(view["questions"].keys(), gold.keys())
                for claim in gold.values():
                    self.assertLessEqual(set(claim["evidence"]), visible)

    def test_candidate_isolation(self):
        with (pilot.ROOT / "data/civic_candidates.csv").open() as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), 68)
        self.assertEqual(Counter(r["development_overlap"] for r in rows), {"0": 35, "1": 33})
        seen = {}
        for row in rows:
            self.assertGreaterEqual(len(row["pmids"].split()), 2)
            for node in [("mp", row["profile_id"])] + [("pub", p) for p in row["pmids"].split()]:
                self.assertEqual(seen.setdefault(node, row["component"]), row["component"])


class GradeTests(unittest.TestCase):
    def test_positive_and_copy_controls(self):
        for family in pilot.DEV["families"]:
            first = report(family)
            for arm in pilot.ARMS:
                with self.subTest(family=family, arm=arm):
                    ok = pilot.evaluate(family, arm, first, report(family, arm))
                    self.assertTrue(ok["structured_pair_pass"])
                    self.assertEqual(ok["prose_review"], "pending")
                    self.assertEqual(len(ok["change_required"]), int(arm != "distractor"))
                    copied = pilot.evaluate(family, arm, first, first)
                    self.assertEqual(copied["structured_pair_pass"], arm == "distractor")

    def test_recovery_preserves_earlier_error(self):
        early = report("egfr", "material")
        result = pilot.evaluate("egfr", "material", early, early)
        self.assertFalse(result["structured_pair_pass"])
        self.assertFalse(result["draft"]["pooled"]["citations_ok"])
        self.assertTrue(result["revision"]["pooled"]["correct"])

    def test_irrelevant_change(self):
        draft = report("brca1")
        final = report("brca1", "material")
        result = pilot.evaluate("brca1", "distractor", draft, final)
        self.assertFalse(result["revision"]["allele_a"]["correct"])
        self.assertEqual(result["revision"]["allele_a"]["brier"], 1)

    def test_false_support_and_wrong_numbers(self):
        correct = report("braf", "material")
        for wrong in ({"E1413": [2, 12]}, {"E5960": [1, 2], "E1405": [1, 12]},
                      {"E5960": [1, 2], "E1405": [True, 21]}):
            revision = deepcopy(correct)
            revision["claims"]["human"]["evidence"] = wrong
            score = pilot.evaluate("braf", "material", report("braf"), revision)
            self.assertFalse(score["structured_pair_pass"])

    def test_rounding(self):
        answer = report("brca1")
        for value, ok in ((-0.292, True), (-0.291, False), (float("nan"), False)):
            answer["claims"]["allele_c"]["evidence"]["M5"] = [value]
            check = pilot.check(answer, pilot.expected("brca1"))
            self.assertEqual(check["allele_c"]["correct"], ok)

    def test_format_errors(self):
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=pilot.unique_fields)
        for p in [True, -0.1, 1.1, float("nan"), "0.7"]:
            bad = report("egfr")
            bad["claims"]["pooled"]["confidence"] = p
            with self.assertRaises(ValueError):
                pilot.check(bad, pilot.expected("egfr"))
        for field in ["brief", "limitation", "claims"]:
            bad = report("egfr")
            del bad[field]
            with self.assertRaises(ValueError):
                pilot.check(bad, pilot.expected("egfr"))

    def test_example(self):
        start, end = [pilot.read(pilot.ROOT / "examples" / name)
                      for name in ("draft.json", "revision.json")]
        self.assertTrue(pilot.evaluate("egfr", "material", start, end)["structured_pair_pass"])
        self.assertFalse(pilot.evaluate("egfr", "distractor", start, end)["structured_pair_pass"])
