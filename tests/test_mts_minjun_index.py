"""Small synthetic checks for the organizer-side M1 pair adapter."""

from copy import deepcopy
import unittest

from tools.mts_minjun_index import Cell, load_aliases, mapping_rows, validate_pair


def fixture():
    cells = []
    giver, receiver = "mtg_rhesus", "mtg_human"
    anchors = ["anchor-a", "anchor-b", "anchor-c"]

    def rows(source, donor, labels):
        start = len(cells)
        cells.extend(Cell(source, donor, label) for label in labels)
        return list(range(start, len(cells)))

    labels = [label for label, n in zip(anchors, (11, 11, 10)) for _ in range(n)]
    common = dict(
        giver=giver, receiver=receiver, modalities=["rna", "rna"], anchors=anchors,
        A=rows(giver, "g1", labels), B=rows(receiver, "h1", labels),
    )
    first, second = [
        dict(common, target=target, C=rows(giver, "g1", [target] * 16),
             D=rows(receiver, "h1-repeat", [target] * 8))
        for target in ("x", "y")
    ]
    spare = {task["D"][0]: list(range(i * 8 + 1000, i * 8 + 1008))
             for i, task in enumerate((first, second))}
    return first, second, cells, spare


class CortexIndexTests(unittest.TestCase):
    def setUp(self):
        self.first, self.second, self.cells, self.spare = fixture()
        self.aliases = load_aliases([
            dict(source="mtg_human", alias="h1-repeat", canonical="h1")
        ])

    def validate(self):
        return validate_pair(
            self.first, self.second, ("first", "second"), self.cells,
            lambda task: [f"f{i}" for i in range(64)],
            lambda cell: self.aliases.get((cell.source, cell.donor), cell.donor),
            self.spare,
        )

    def test_verified_alias_allows_same_donor_across_b_and_d(self):
        pair, eligible = self.validate()
        self.assertEqual(pair.receiver_donor, "h1")
        self.assertTrue(eligible)
        self.aliases.clear()
        with self.assertRaisesRegex(ValueError, "Inconsistent donor"):
            self.validate()

    def test_seven_spare_cells_exclude_whole_pair(self):
        self.assertTrue(self.validate()[1])
        for task in (self.first, self.second):
            with self.subTest(target=task["target"]):
                original = deepcopy(self.spare)
                self.spare[task["D"][0]].pop()
                self.assertFalse(self.validate()[1])
                self.spare = original

    def test_duplicate_or_chained_aliases_are_rejected(self):
        alias = dict(source="mtg_human", alias="h1-repeat", canonical="h1")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_aliases([alias, alias])
        with self.assertRaisesRegex(ValueError, "canonical"):
            load_aliases([alias, dict(source="mtg_human", alias="h1", canonical="h2")])

    def test_mapping_preserves_shared_id_and_request_order(self):
        from dataclasses import replace

        right, _ = self.validate()
        left = replace(right, giver="mtg_marmoset", requests=("left-x", "left-y"))
        rows = list(mapping_rows([(left, right)], lambda _: "comparison"))
        self.assertEqual([row["comparison_id"] for row in rows], ["comparison"] * 2)
        self.assertEqual([row["split"] for row in rows], ["development"] * 2)
        self.assertEqual([(row["first"], row["second"]) for row in rows],
                         [("left-x", "left-y"), ("first", "second")])
