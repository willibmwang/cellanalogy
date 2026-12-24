"""Regression checks on the published aggregate tables, independent of local measured data."""

import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1] / "evaluation/results/mmd"


def table(name):
    with (ROOT / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


class DevelopmentRelease(unittest.TestCase):
    def test_provenance(self):
        manifest = json.loads((ROOT / "manifest.json").read_text())
        self.assertEqual(manifest["grader"], "mmd-v1")
        for path, expected in manifest["files"].items():
            content = (ROOT / path).read_bytes()
            self.assertEqual(sha256(content).hexdigest(), expected)
            self.assertFalse(
                {"task", "donor", "template", "prediction", "target", "A", "B", "C", "D"}.intersection(
                    content.decode().splitlines()[0].split(",")
                )
            )

    def test_matching_denominators(self):
        for model in table("overall"):
            name = model["model"]
            primary = [g for g in table("directions") if g["model"] == name]
            paired = [g for g in table("noninferiority") if g["model"] == name]
            self.assertEqual(len(primary), 24)
            self.assertEqual(sum(int(g["tasks"]) for g in primary), 24190)
            self.assertEqual(sum(int(g["evaluated"]) for g in paired), 20336)
            self.assertEqual(
                sum(int(g["evaluated"]) for g in paired if g["family"] == "animal-human"), 7894
            )
            self.assertAlmostEqual(float(model["mmd2"]), sum(float(g["mmd2"]) for g in primary) / 24)
            for row in paired:
                self.assertEqual(row["eligible"], row["evaluated"])
                self.assertTrue(
                    isclose(
                        float(row["delta"]),
                        float(row["generated"]) - 1.1 * float(row["real"]),
                        abs_tol=1e-8,
                    )
                )
                self.assertEqual(row["decision"] == "descriptive", int(row["donors"]) < 6)
                if row["decision"] != "descriptive":
                    self.assertEqual(
                        row["decision"] == "within-margin", float(row["adjusted_upper"]) < 0
                    )

    def test_interventions(self):
        pairs = table("targets")
        self.assertEqual(
            sum(int(row["comparisons"]) for row in pairs if row["model"] == "poisson-abc"), 5418
        )
        self.assertTrue(all(float(r["target_win"]) == 0.5 for r in pairs if r["model"] == "resample-b"))
        self.assertEqual(len(table("controls_by_seed")), 5 * 6 * 24)
        self.assertEqual(len(table("folds")), 16)
