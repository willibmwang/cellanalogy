"""Two-anchor prostate design, using synthetic row indices and no count matrices."""

from copy import deepcopy
from types import SimpleNamespace
import unittest

try:
    import anndata
    import pandas as pd
except ImportError:
    pd = None

if pd is not None:
    from tools.prostate_pairs import build, summary


def fixture():
    obs, tasks, indices = [], [], {}
    names = ["prostate_mouse", "prostate_human"]
    for source in names:
        for donor in range(3):
            for label in "abcd":
                n = 10 if label == "d" else 32
                indices[source, donor, label] = list(range(len(obs), len(obs) + n))
                for i in range(n):
                    obs.append(
                        dict(
                            source=source,
                            donor=donor,
                            unit=donor,
                            cell_type=label,
                            partition="context" if i < 24 else "reference",
                        )
                    )
    for giver, receiver in (names, names[::-1]):
        for target in "abc":
            labels = [x for x in "abcd" if x != target]
            for i in range(3):
                j = (i + int(target == "c")) % 3

                def anchors(name, donor):
                    return sum([indices[name, donor, x][:11] for x in labels], [])

                tasks.append(
                    dict(
                        giver=giver,
                        receiver=receiver,
                        track="species",
                        modalities=["rna", "rna"],
                        id=str(len(tasks)),
                        target=target,
                        anchors=labels,
                        A=anchors(giver, i),
                        B=anchors(receiver, j),
                        C=indices[giver, i, target][:16],
                        D=indices[receiver, j, target][24:],
                    )
                )
    return SimpleNamespace(data=SimpleNamespace(obs=pd.DataFrame(obs))), tasks


@unittest.skipIf(pd is None, "Install alpha/requirements.txt")
class ProstateTests(unittest.TestCase):
    def test_matched_queries_and_original_roles(self):
        reader, tasks = fixture()
        saved = deepcopy(tasks)
        paired = build(reader, tasks)
        self.assertEqual(tasks, saved)
        self.assertEqual(build(reader, reversed(tasks)), paired)
        self.assertEqual(len(paired), 18)
        self.assertEqual(len({t["id"] for pair in paired for t in pair}), 36)
        for a, b in paired:
            self.assertEqual((a["A"], a["B"]), (b["A"], b["B"]))
            self.assertEqual(a["anchors"], b["anchors"])
            self.assertEqual(len(set(a["anchors"] + [a["target"], b["target"]])), 4)
            for t in (a, b):
                self.assertTrue(t["id"].startswith("prostate2-"))
                self.assertEqual([len(t[k]) for k in "ABCD"], [20, 20, 16, 8])
                for support, target in ["AC", "BD"]:
                    self.assertTrue(
                        any(
                            set(t[support]) <= set(base[support]) and t[target] == base[target]
                            for base in tasks
                        )
                    )
            if (a["target"], b["target"]) == ("a", "b"):
                self.assertTrue(any(t["C"] == a["C"] and t["D"] == a["D"] for t in tasks))

    def test_joint_spares_and_duplicate_donors(self):
        reader, tasks = fixture()
        paired = build(reader, tasks)
        totals = list(summary(reader, tasks, paired))
        self.assertEqual([x["eligible_pairs"] for x in totals], [9, 9])
        self.assertEqual([x["spare_cells"] for x in totals], [72, 72])
        obs = reader.data.obs
        idx = obs[(obs.source == "prostate_human") & (obs.donor == 0) & (obs.cell_type == "a")]
        obs.loc[idx.index[23], "partition"] = "unused"
        self.assertEqual([x["eligible_pairs"] for x in summary(reader, tasks, paired)], [9, 3])
        obs.loc[obs.donor == 2, "donor"] = 1
        self.assertEqual(build(reader, tasks), [])

    def test_shared_labels_alone_do_not_make_matched_rows(self):
        reader, tasks = fixture()
        # Keep label and donor identical but change the first anchor's literal row identity.
        tasks[0]["A"][0] += 12
        self.assertEqual(len(build(reader, tasks)), 15)
        tasks[0]["D"][0] = tasks[0]["B"][0]
        with self.assertRaises(ValueError):
            build(reader, tasks)
