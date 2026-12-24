"""Structural fixtures for pipeline tests only. No fixture enters a data release."""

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

        check(self.root)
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
        with self.assertRaises(FileExistsError):
            build(self.root, "alpha-001", self.names)
        with self.assertRaises(ValueError):
            build(self.root, "alpha-002", self.names[:1])
        self.assertEqual((self.root / "combined").resolve().name, "alpha-001")
        from alpha.build import extend

        after = extend(self.root, "alpha-002", self.names[2:])
        self.assertGreater(after["cells"], before["cells"])
        self.assertEqual((self.root / "combined").resolve().name, "alpha-002")
