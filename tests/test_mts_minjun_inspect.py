"""Test local pair inspection without opening any measured data."""

import csv
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

if __package__:
    from .test_mts_minjun_index import fixture
else:
    from test_mts_minjun_index import fixture

from tools.mts_minjun_index import validate_pair
from tools.mts_minjun_inspect import annotation_rows, pair_views, write_inspection


class Column(list):
    def tolist(self):
        return list(self)


def matrix(rows, value):
    return [[value] * 64 for _ in rows]


class ToyReader:
    def __init__(self, cells):
        obs = {
            "batch": Column(f"{cell.donor}|dataset|v3" for cell in cells),
            "donor": Column(cell.donor for cell in cells),
            "cell_type": Column(cell.label for cell in cells),
            "assay": Column("10x 3' v3" for _ in cells),
        }
        self.data = SimpleNamespace(obs=obs)

    def model_input(self, task):
        return dict(giver={"feature_ids": list(range(64))},
                    receiver={"feature_ids": list(range(64, 128))},
                    **{role: matrix(task[role], 1) for role in "ABC"})

    def reference(self, task):
        return Column(matrix(task["D"], 2))


class InspectTests(unittest.TestCase):
    def setUp(self):
        first, second, cells, spare = fixture()
        right, _ = validate_pair(
            first, second, ("rx", "ry"), cells, lambda task: tuple(map(str, range(64))),
            lambda cell: cell.donor.removesuffix("-repeat"), spare,
        )
        from tools.mts_minjun_index import Cell

        offset = len(cells)
        marmoset = [
            dict(task, giver="mtg_marmoset",
                 A=[offset + i for i in task["A"]], C=[offset + i for i in task["C"]])
            for task in (first, second)
        ]
        cells += [
            Cell("mtg_marmoset", cell.donor, cell.label) for cell in cells
        ]
        self.matches = [
            (replace(right, giver="mtg_marmoset", giver_donor="marmoset-g1",
                     requests=("mx", "my")), right)
        ]
        self.tasks = dict(zip(("mx", "my", "rx", "ry"), (*marmoset, first, second), strict=True))
        self.reader = ToyReader(cells)

    def test_pair_view_keeps_both_target_references_in_order(self):
        views = list(pair_views(self.matches, self.tasks))
        self.assertEqual([row["Pair"] for row, _, _ in views], ["CMP-01-M", "CMP-01-R"])
        row, _, roles = views[0]
        self.assertEqual([row[f"{role}_n"] for role in roles], [32, 32, 16, 8, 16, 8])
        self.assertEqual(roles["D_X"], self.tasks["mx"]["D"])
        self.assertEqual(roles["D_Y"], self.tasks["my"]["D"])
        self.assertNotEqual(row["D_X_rows"], row["D_Y_rows"])

    def test_review_reports_evidence_without_donor_ids(self):
        self.reader.data.obs["batch"][self.tasks["mx"]["B"][0]] = "h1|other-dataset|v3"
        rows = list(annotation_rows(list(pair_views(self.matches, self.tasks)), self.reader.data.obs))
        human = next(row for row in rows if row["Source"] == "mtg_human")
        self.assertEqual(len(rows), 3)
        self.assertEqual(human["Distinct_normalized_donors"], 1)
        self.assertEqual(human["Dataset_and_tech_strata"], "dataset / v3; other-dataset / v3")
        self.assertEqual(human["Donors_with_multiple_recorded_strata"], 1)
        self.assertIn("Unknown", human["Physical_pooling"])
        self.assertNotIn("h1", repr(rows))

    def test_csv_and_optional_count_export(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            write_inspection(output, self.reader, self.matches, self.tasks, include_counts=True)
            with (output / "pairs.csv").open(encoding="utf-8-sig") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 2)
            rows = [json.loads(line) for line in (output / "pair-counts.jsonl").read_text().splitlines()]
            self.assertEqual([row["target"] for row in rows], ["X", "Y", "X", "Y"])
            for record in rows:
                self.assertEqual([len(record[role]) for role in "ABCD"], [32, 32, 16, 8])
                self.assertEqual(len(record["D"][0]), 64)
                self.assertEqual(record["D"][0][0], 2)
