"""Check the public paired index without measured data or scientific packages."""

import csv
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
COUNTS = (
    "directions contrasts templates pairs input_slots distinct_inputs supports "
    "target_labels study_donors receiver_donors hidden_row_sets pilot_inputs "
    "pairs_with_pilot_input pilot_hidden_row_sets"
).split()


class PairedCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "alpha/metadata/paired_core.csv").open() as file:
            table = csv.DictReader(file)
            cls.columns = table.fieldnames
            cls.rows = [dict(row, **{k: int(row[k]) for k in COUNTS}) for row in table]
        (cls.total,) = [row for row in cls.rows if row["level"] == "all"]
        cls.families = [row for row in cls.rows if row["level"] == "family"]
        cls.directions = [row for row in cls.rows if row["level"] == "direction"]

    def test_public_inventory(self):
        self.assertEqual(self.columns, ["level", "family", "tissue", "direction"] + COUNTS)
        self.assertEqual(len(self.rows), 27)
        self.assertEqual(len(self.families), 4)
        self.assertEqual(len({row["direction"] for row in self.directions}), 22)
        self.assertEqual(
            [self.total[k] for k in COUNTS],
            [22, 228, 2509, 10556, 21112, 15804, 6314, 46, 52, 52, 428, 43, 62, 59],
        )

    def test_additive_counts(self):
        # A donor, type or hidden set can appear in more than one direction.
        for group in self.families + [self.total]:
            children = (
                [d for d in self.directions if d["family"] == group["family"]]
                if group["family"]
                else self.families
            )
            for key in COUNTS[:7] + ["pilot_inputs", "pairs_with_pilot_input"]:
                with self.subTest(family=group["family"], field=key):
                    self.assertEqual(group[key], sum(d[key] for d in children))

    def test_donor_and_request_counts(self):
        for row in self.directions:
            with self.subTest(direction=row["direction"]):
                self.assertGreaterEqual(row["receiver_donors"], 3)
                self.assertGreaterEqual(row["pairs"], 3 * row["templates"])
                self.assertEqual(row["input_slots"], 2 * row["pairs"])
                self.assertLessEqual(2 * row["supports"], row["distinct_inputs"])
                self.assertLessEqual(row["distinct_inputs"], row["input_slots"])
                self.assertLessEqual(row["pilot_hidden_row_sets"], row["hidden_row_sets"])
                self.assertLessEqual(row["pilot_inputs"], 2 * row["pairs_with_pilot_input"])
                self.assertLessEqual(row["pairs_with_pilot_input"], row["pairs"])

    def test_animal_to_human_coverage(self):
        by_tissue = {}
        for row in self.directions:
            if row["family"] == "animal-human":
                key = row["tissue"]
                by_tissue[key] = by_tissue.get(key, 0) + row["pairs"]
        self.assertEqual(
            by_tissue,
            {"lung": 4083, "subcutaneous adipose tissue": 152, "middle temporal gyrus": 57},
        )
