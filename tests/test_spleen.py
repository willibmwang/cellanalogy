"""Synthetic structural tests for the private spleen staging gate."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import anndata as ad
    import numpy as np
    import pandas as pd
    from scipy import sparse
except ImportError:
    ad = None
else:
    from alpha.sources import spleen


def fixture(slug, target=32):
    labels = np.repeat(["CL:0000001", "CL:0000002", "CL:0000003", "CL:0000004"], [11, 10, 11, target])
    donors = (
        ["TSP1", "TSP2", "TSP3", "TSP4"] if slug == "human" else ["3-M-1", "3-M-2", "3-M-3", "3-M-4"]
    )
    spec = spleen.SAMPLES[slug]
    return pd.DataFrame(
        dict(
            donor_id=np.repeat(donors, len(labels)),
            cell_type_ontology_term_id=np.tile(labels, 4),
            tissue_ontology_term_id="UBERON:0002106",
            assay=spec["assay"],
            assay_ontology_term_id=spec["chemistry"],
            disease="normal",
            suspension_type="cell",
            tissue_type="tissue",
            **{"10X_run": np.repeat(donors, len(labels))},
        ),
        index=[f"{slug}-{k}" for k in range(len(labels) * 4)],
    )


@unittest.skipIf(ad is None, "Install alpha/requirements.txt first")
class SpleenTests(unittest.TestCase):
    def setUp(self):
        self.excluded = {"human": {"TSP4"}, "mouse": {"3-M-4"}}

    def test_development_excludes_locked_aliases(self):
        from alpha.confirmation import guard_development

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "confirmation"
            path.mkdir()
            filename = "omnigenobench_alpha.h5ad"
            (path / filename).write_bytes(b"matrix")
            (path / "manifest.json").write_text(
                json.dumps({"files": {filename: spleen.checksum(path / filename)}})
            )
            held = pd.DataFrame(
                {"source": ["tabula_spleen_mouse", "tabula_spleen_human"], "donor": ["3-M-7", "TSP1"]}
            )
            dev = pd.DataFrame(
                {
                    "source": ["tabula_mouse", "tabula_human"],
                    "species": ["Mouse", "Human"],
                    "donor": ["3-M-5", "TSP2"],
                }
            )
            with patch("alpha.confirmation.read_obs", return_value=held):
                guard_development(path.parent, dev)
                for pair in [["3-M-6/7", "TSP2"], ["3_7_M", "TSP2"], ["3-M-5", "TSP1"]]:
                    with self.assertRaisesRegex(ValueError, "Reserved donor"):
                        guard_development(path.parent, dev.assign(donor=pair))

    def test_pool_and_plate_aliases(self):
        self.assertEqual(spleen.individuals("mouse", ["3-M-7/8", "3_8_M"]), {"3-M-7", "3-M-8"})
        with self.assertRaises(ValueError):
            spleen.individuals("mouse", ["unknown"])

    def test_qc_rejects_mixed_inputs(self):
        frame = fixture("human")
        for i, (column, value) in enumerate(
            [
                ("donor_id", "TSP1/TSP2"),
                ("assay", "Smart-seq2"),
                ("assay_ontology_term_id", "EFO:0009899"),
                ("tissue_ontology_term_id", "UBERON:0002048"),
                ("cell_type_ontology_term_id", "CL:0000000"),
                ("disease", "other"),
                ("suspension_type", "nucleus"),
            ]
        ):
            frame.loc[frame.index[i], column] = value
        table, _ = spleen.candidates(frame, "human")
        self.assertEqual(len(table), len(frame) - 7)
        self.assertEqual(table.index.tolist(), frame.index[7:].tolist())

    def test_all_four_labels_and_three_donors(self):
        tables = {s: spleen.candidates(fixture(s, 24), s)[0] for s in spleen.SAMPLES}
        _, eligible = spleen.qualify(tables, self.excluded)
        self.assertEqual(eligible["templates_per_direction"], 1)
        for row in (0, 11, 32):  # Lose a large anchor, a small anchor or a target cell.
            changed = {**tables, "mouse": tables["mouse"].drop(index=f"mouse-{row}")}
            _, rejected = spleen.qualify(changed, self.excluded)
            self.assertEqual(rejected["templates_per_direction"], 0)

    def test_excluding_pool_members_does_not_count_individuals_twice(self):
        tables = {s: spleen.candidates(fixture(s), s)[0] for s in spleen.SAMPLES}
        self.excluded["mouse"] = spleen.individuals("mouse", ["3-M-3/4", "3_4_M"])
        groups, report = spleen.qualify(tables, self.excluded)
        self.assertEqual(report["remaining_donors"], {"human": 3, "mouse": 2})
        self.assertEqual(groups, {"human": set(), "mouse": set()})

    def test_private_stage_uses_raw_counts_and_rechecks_overlap(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            paths = {}
            for slug in spleen.SAMPLES:
                frame = fixture(slug, 105 if slug == "human" else 24)
                genes = pd.DataFrame(
                    {"feature_name": ["G", "H"], "feature_biotype": ["gene", "other"]}, index=["g", "h"]
                )
                a = ad.AnnData(sparse.csr_matrix(np.full((len(frame), 2), 7)), obs=frame, var=genes)
                a.raw = a.copy()
                a.X = a.X.astype(float) / 3
                paths[spleen.SAMPLES[slug]["name"]] = root / (slug + ".h5ad")
                a.write_h5ad(paths[spleen.SAMPLES[slug]["name"]])

            def read_local(spec, offline, directory):
                self.assertTrue(offline)
                return paths[spec["name"]], "fixture"

            with patch.object(spleen, "retrieve", read_local), patch.object(
                spleen, "development", return_value=self.excluded
            ), patch.object(spleen, "lung_exclusions", return_value=(self.excluded, {"3-M-1"})):
                report = spleen.stage(root, True)
                self.assertEqual(report["screen"]["episodes"], 6)
                self.assertEqual(report["after_full_lung_and_mouse_plate"]["templates_per_direction"], 0)
                self.assertEqual(report["screen"]["human"]["groups_with_eight_spares"], 3)
                self.assertEqual(report["screen"]["mouse"]["groups_with_eight_spares"], 0)
                self.assertFalse((root / "combined").exists())
                lock = root / "staging" / "confirmation_spleen"
                self.assertEqual(
                    json.loads((lock / "manifest.json").read_text()), spleen.stage(root, True)
                )
                data = ad.read_h5ad(lock / "tabula_spleen_human.h5ad")
                self.assertEqual(data.shape, ((32 + 96) * 3, 1))
                self.assertTrue(np.all(data.X.data == 7))
                self.excluded["mouse"].add("3-M-2")
                with self.assertRaisesRegex(ValueError, "overlap"):
                    spleen.stage(root, True)
                (lock / "tabula_spleen_mouse.h5ad").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "Changed lock"):
                    spleen.stage(root, True)
