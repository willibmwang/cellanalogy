"""Small synthetic donor rotations for the optional offline diversity preview."""

from collections import defaultdict
from copy import deepcopy
import unittest

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from tools.reconstruct_pairs import Menu, choose, inventory, menus
    from tools.audit_lung_bridge import capacity


def sample(assay=False):
    tasks = []
    for x in range(2):
        for i in range(3):
            # Different donor rotations mean no fixed A/B match between the two targets.
            j = i if assay else 3 + (i + x) % 3
            tasks.append(
                dict(
                    track="modality" if assay else "species",
                    modalities=["rna", "protein" if assay else "rna"],
                    giver="source",
                    receiver="source" if assay else "receiver",
                    A=[i],
                    B=[j],
                    C=[10 + i + 10 * x],
                    D=[50 + j + 10 * x],
                    anchors=["a", "b", "c"],
                    target=str(x),
                    id=str((i, x)),
                )
            )
    return tasks, list(range(6)), {t["D"][0]: list(range(8)) for t in tasks}


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class ReconstructionTests(unittest.TestCase):
    def test_realign_donors_without_switching_targets_or_roles(self):
        tasks, donors, spare = sample()
        original = deepcopy(tasks)
        counts = inventory(tasks, donors, spare)
        self.assertEqual([r["rotations"] for r in counts], [0, 3, 0, 3])
        (menu,) = menus(tasks, donors, spare)
        pairs = list(menu.pairs((3, 3)))
        self.assertEqual(len(pairs), 3)
        for x, y in pairs:
            self.assertEqual((x["A"], x["B"]), (y["A"], y["B"]))
            for t in (x, y):
                for roles in ["AC", "BD"]:
                    self.assertTrue(
                        any(
                            all(s[k] == t[k] for k in roles) and s["target"] == t["target"]
                            for s in original
                        )
                    )
        self.assertEqual(tasks, original)
        self.assertEqual(list(next(menus(reversed(tasks), donors, spare)).pairs((3, 3))), pairs)

    def test_recheck_both_targets_and_donor_floor(self):
        tasks, donors, spare = sample()
        spare[tasks[-1]["D"][0]].pop()
        self.assertFalse(list(menus(tasks, donors, spare)))
        donors[2] = donors[1]
        with self.assertRaises(ValueError):
            list(menus(tasks, donors))

    def test_assay_pairs_use_the_same_cells(self):
        (menu,) = menus(*sample(True))
        self.assertTrue(all(t["A"] == t["B"] for pair in menu.pairs((3, 3)) for t in pair))

    def test_choice_rewards_coverage_over_duplicate_pairs(self):
        options = defaultdict(lambda: defaultdict(list))
        for d, choice in [("a", ("1", "2")), ("b", ("1", "2")), ("b", ("3", "4"))]:
            options[d][choice].append(Menu(d, ("i", "j", "k"), choice, {}, {}, False))
        selected = list(choose(options))
        self.assertEqual({x for m in selected for x in m.targets}, set("1234"))

    def test_lung_study_support_is_joint_and_counts_people(self):
        units = defaultdict(set)
        for s in ["source", "destination"]:
            for x in ["CL:1", "CL:2"]:
                for role in ["target", "calibrated"]:
                    units[s, x, role] = {(i, "one") for i in range(3)}
            for x in ["CL:3", "CL:4", "CL:5"]:
                for size in [10, 11]:
                    units[s, x, size] = {(i, "one") for i in range(3)}
        result = capacity(units, "source", "destination")
        self.assertEqual(result, dict(target_pairs=1, templates=1, paired_rotations=3))
        units["destination", "CL:1", "calibrated"] = {(0, "one"), (0, "two"), (1, "one")}
        self.assertEqual(capacity(units, "source", "destination")["target_pairs"], 0)
