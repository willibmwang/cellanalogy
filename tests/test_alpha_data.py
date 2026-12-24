"""Structural fixtures for pipeline tests only. No fixture enters a data release."""

import csv
import gzip
import json
from pathlib import Path
import tempfile
import unittest

try:
    import anndata as ad
    import numpy as np
    import pandas as pd
    from scipy import sparse
except ImportError:
    ad = None


@unittest.skipIf(ad is None, "Install alpha/requirements.txt first")
class DataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "staging").mkdir()
        self.names = ["test_one", "test_two", "test_pair"]
        for i, name in enumerate(self.names):
            types = (["a"] * 11 + ["b"] * 10 + ["c"] * 11 + ["d"] * 24) * 3
            obs = pd.DataFrame(
                dict(
                    species=name,
                    tissue="t",
                    assay="test",
                    cell_type=types,
                    donor=np.repeat(["p", "q", "r"], 56),
                    batch="batch",
                ),
                index=[str(k) for k in range(len(types))],
            )
            ids = [f"x{k}" for k in range(75)]
            x = sparse.csr_matrix(np.arange(len(obs) * 75).reshape(len(obs), 75) % 18)
            data = ad.AnnData(x, obs=obs, var=pd.DataFrame(dict(symbol=ids), index=ids))
            if i == 2:
                data.obsm["protein"] = x[:, :3]
                data.uns["protein_features"] = np.array(["a", "b", "c"])
            data.write_h5ad(self.root / "staging" / f"{name}.h5ad")

    def test_stream_and_references(self):
        from alpha.build import build
        from alpha.export import Reader
        from alpha.verify import verify

        card = build(self.root, "alpha-001", self.names)
        self.assertEqual(card["episodes"], 12)
        from alpha.check import check

        check(self.root, "alpha-001")
        reader = Reader(self.root / "combined")
        tasks = list(reader.tasks())
        with gzip.open(reader.path / "model_inputs/inputs.jsonl.gz", "rt") as f:
            items = list(map(json.loads, f))
        self.assertEqual(len(items), len(tasks))
        for item, task in zip(items, tasks):
            self.assertTrue(set(item).isdisjoint({"D", "target", "anchors", "donor", "batch"}))
            self.assertEqual(list(reader.reference(task).shape), item["output_shape"])
            self.assertEqual(len(item["B"][0]), item["output_shape"][1])
            self.assertEqual(reader.model_input(task), item)
        task = tasks[-1]
        hidden = task["D"]
        # Changing hidden measurements cannot change the worker view.
        for i in hidden:
            reader.data.X.data[reader.data.X.indptr[i] : reader.data.X.indptr[i + 1]] = 999
        self.assertEqual(reader.model_input(task), items[-1])
        task["D"][0] = task["C"][0]
        with self.assertRaises(ValueError):
            verify(reader.data, tasks)

    def test_version_updates(self):
        from alpha.build import build

        before = build(self.root, "alpha-001", self.names[:2])
        combined = self.root / "combined"
        self.assertFalse(combined.is_symlink())
        marker = combined.stat().st_ino
        (combined / "notes.txt").write_text("Keep")
        with self.assertRaises(FileExistsError):
            build(self.root, "alpha-001", self.names)
        with self.assertRaises(ValueError):
            build(self.root, "alpha-002", self.names[:1])
        self.assertEqual(json.loads((combined / "manifest.json").read_text())["version"], "alpha-001")
        from alpha.build import extend

        after = extend(self.root, "alpha-002", self.names[2:])
        self.assertGreater(after["cells"], before["cells"])
        self.assertEqual(combined.stat().st_ino, marker)
        self.assertEqual((combined / "notes.txt").read_text(), "Keep")
        self.assertEqual(list(self.root.glob("combined*")), [combined])
        self.assertFalse((self.root / "releases").exists())
        self.assertEqual(json.loads((combined / "manifest.json").read_text())["version"], "alpha-002")
        coverage = json.loads((combined / "metadata/summary.json").read_text())
        self.assertEqual(coverage["version"], "alpha-002")
        self.assertEqual(coverage["episodes"], after["episodes"])

    def test_merge_only_known_shared_study_donors(self):
        from alpha.coverage import donor_key

        self.assertEqual(donor_key("bmmc_cite", "p"), donor_key("bmmc_multiome", "p"))
        self.assertNotEqual(donor_key("bmmc_cite", "p"), donor_key("bmmc_multiome", "q"))
        self.assertNotEqual(donor_key("tabula_human", "p"), donor_key("travaglini_human", "p"))

    def test_lung_control_reuses_animal_rows_and_checks_assay(self):
        from alpha.build import build
        from alpha.export import Reader

        names = ["tabula_mouse", "tabula_lemur", "travaglini_human"]
        for i, name in enumerate(names):
            obj = ad.read_h5ad(self.root / "staging" / (self.names[i % 2] + ".h5ad"))
            obj.obs["species"] = ["Mouse", "Mouse lemur", "Human"][i]
            obj.obs["assay"] = "10x 3' v2"
            obj.obs["tissue"] = "lung"
            obj.obs["cell_type"] = obj.obs.cell_type.map(
                {k: f"CL:{n:07}" for n, k in enumerate("abcd", 1)}
            )
            obj.write_h5ad(self.root / "staging" / (name + ".h5ad"))
        card = build(self.root, "alpha-001", names)
        self.assertEqual(len(card["directions"]), 6)
        self.assertEqual(card["cells"], 3 * 168)
        reader = Reader(self.root / "combined")
        refs = {
            name: {
                tuple(t["D"]) for t in reader.tasks() if t["giver"] == name and t["receiver"] == names[2]
            }
            for name in names[:2]
        }
        self.assertEqual(refs[names[0]], refs[names[1]])
        self.check_human_receiver_metadata(reader)
        obj.obs["assay"] = "10x 3' v3"
        obj.write_h5ad(self.root / "staging" / (names[-1] + ".h5ad"))
        with self.assertRaisesRegex(ValueError, "chemistry"):
            build(self.root, "alpha-002", names)

    def check_human_receiver_metadata(self, reader):
        from alpha.donor_controls import cases
        from alpha.reliability import anchor_check, wins

        output = reader.path / "metadata"
        summary = json.loads((output / "summary.json").read_text())
        self.assertEqual(summary["study_donors"], 9)
        self.assertEqual(summary["distinct_label_strings"], 4)
        self.assertEqual(summary["target_labels"], 1)
        self.assertEqual(summary["directed_templates"], 6)
        self.assertEqual(summary["distinct_reference_sets"], 9)
        self.assertEqual(summary["cross_species_human_receiver"]["templates"], 2)
        with (output / "species.csv").open() as f:
            self.assertEqual(sum(int(r["study_donors"]) for r in csv.DictReader(f)), 9)
        with (output / "human_receiver_templates.csv").open() as f:
            self.assertEqual([r["receiver_donors"] for r in csv.DictReader(f)], ["3", "3"])
        with (output / "donor_controls.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 6)
        tasks = {x["id"]: x for x in reader.tasks()}
        inputs = list(cases(reader))
        self.assertEqual(len(inputs), 6)
        for row, item, reference in inputs:
            fixed = tasks[row["fixed_ac_and_panel"]]
            matched = tasks[row["matched_bd"]]
            other = tasks[row["swapped_b"]]
            donor = reader.data.obs.donor
            self.assertNotEqual(donor.iat[matched["B"][0]], donor.iat[other["B"][0]])
            self.assertTrue(set(item).isdisjoint({"D", "target", "anchors", "donor", "batch"}))
            for field in ["A", "C", "receiver", "giver"]:
                self.assertEqual(item[field], reader.model_input(fixed)[field])
            _, y, cols = reader.panel(fixed, 1, 64)
            np.testing.assert_array_equal(item["B"], y[matched["B"]][:, cols].toarray())
            np.testing.assert_array_equal(reference, y[matched["D"]][:, cols].toarray())
        self.assertEqual(next(anchor_check(reader))["donors"], 3)
        self.assertAlmostEqual(wins(np.zeros((1, 2)), np.zeros((3, 2)), 0), 1 / 3)

    def test_matched_controls_require_replication_in_both_human_cohorts(self):
        from alpha.controls import matched, V2, V3

        tasks = []
        donors = []
        for i in range(3):
            donors.extend([f"mouse{i}", f"v2-{i}", f"v3-{i}"])
            for col, human in enumerate([V2, V3], 1):
                tasks.append(
                    dict(
                        giver=human,
                        receiver="tabula_mouse",
                        A=[3 * i + col],
                        B=[3 * i],
                        D=[30 + i],
                        anchors=["x", "y", "z"],
                        target="target",
                        id=f"{human}-{i}",
                    )
                )
        self.assertEqual(len(list(matched(tasks, donors))), 3)
        self.assertEqual(len(list(matched(tasks, donors[:-1] + [donors[2]]))), 0)
        tasks[-1]["D"] = [999]
        self.assertEqual(len(list(matched(tasks, donors))), 0)
