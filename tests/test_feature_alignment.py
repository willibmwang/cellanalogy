"""Offline M3 checks. Only invented metadata and counts."""

from functools import lru_cache
from types import SimpleNamespace
import unittest

try:
    import anndata
    import numpy as np
    import pandas as pd
    from scipy.sparse import block_diag, csr_matrix
except ImportError:
    anndata = None

if anndata is not None:
    from alpha.export import Reader
    from evaluation.feature_alignment import Alignment, CONDITIONS, GIVERS, HUMAN, MTG, restore_order
    from evaluation.mmd import bandwidth, mmd2


def synthetic_reader(shared=70, extra=2):
    """Two giver pairs with one human B. Extra unmapped genes dominate native detection."""
    rng = np.random.default_rng(7)
    features, blocks, tasks = [], [], []
    for i, source in enumerate(MTG):
        genes = [f"G{j}" for j in range(shared)]
        if source != HUMAN:
            genes = list(np.roll(genes, i + 1))
        for j, gene in enumerate(genes + [""] * extra):
            name = gene if source == HUMAN and gene else f"{source}-symbol-{j}"
            features.append((source, f"id-{j}", name, gene))
        block = rng.poisson(1, size=(64, shared + extra))
        block[:, shared:] = 10
        blocks.append(csr_matrix(block))
        if source == HUMAN:
            continue
        for k, target in enumerate(("X", "Y")):
            start = i * 64
            tasks.append(dict(
                id=f"{i}-{k}", track="species", giver=source, receiver=HUMAN, modalities=["rna", "rna"],
                anchors=["a", "b", "c"], target=target,
                A=list(range(start, start + 32)), B=list(range(128, 160)),
                C=list(range(start + 32 + k * 16, start + 48 + k * 16)),
                D=list(range(160 + k * 16, 168 + k * 16)),
            ))
    var = pd.DataFrame(features, columns=["source", "feature_id", "symbol", "ortholog"])
    obs = pd.DataFrame(dict(
        source=[s for s in MTG for _ in range(64)],
        donor="toy", unit="toy", tissue="middle temporal gyrus",
        cell_type=(["a"] * 11 + ["b"] * 11 + ["c"] * 10 + ["X"] * 16 + ["Y"] * 16) * 3,
        partition=["context"] * 160 + (["reference"] * 8 + ["context"] * 8) * 2,
    ))
    reader = Reader.__new__(Reader)
    reader.data = SimpleNamespace(var=var, obs=obs, X=block_diag(blocks, format="csr"))
    reader.ids, reader.symbols = var.feature_id.to_numpy(), var.symbol.to_numpy()
    reader.columns = {s: np.flatnonzero(var.source == s) for s in MTG}
    reader.sources = {s: dict(species=s, assay="toy") for s in MTG}
    reader.cached = lru_cache(maxsize=128)(reader._panel)
    reader.tasks = lambda: iter(tasks)
    return reader


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt for M3 checks")
class FeatureAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.reader = synthetic_reader()
        self.var = self.reader.data.var
        self.x, self.y, self.u, self.v = self.reader.tasks()
        self.audit = Alignment(self.var)

    def test_source_wide_ambiguity_and_unavailable_mapping(self):
        # Duplicate keys outside the 64-column panel invalidate their partners inside.
        v = self.var.copy()
        v.loc[65, ["symbol", "ortholog"]] = v.loc[0, ["symbol", "ortholog"]]
        v.loc[2, "ortholog"] = v.loc[1, "ortholog"]
        v.loc[3, "ortholog"] = "A;B"
        v.loc[4, "feature_id"] = ""
        v.loc[5, "ortholog"] = ""
        v.loc[6, "symbol"] = v.loc[7, "symbol"]
        v.loc[v.source == GIVERS[1], "source"] = "other"
        audit = Alignment(v)
        self.assertNotEqual(audit.mapping_sha256, self.audit.mapping_sha256)
        report = audit.overlap(GIVERS[0], range(64), "other", range(72, 136))
        self.assertEqual(report["giver"], dict(usable=56, empty=1, unmapped=1, ambiguous=2,
                                               duplicated=1, one_to_many=3, unavailable=0))
        self.assertEqual(report["receiver"]["unavailable"], 64)
        self.assertIsNone(report["shared"])
        self.assertEqual(audit.eligible, 0)

    def test_exact_overlap_and_wrong_source(self):
        # A rotated animal panel has 63 genes in common and no positional matches.
        args = (GIVERS[0], range(64), HUMAN, range(144, 208))
        report = self.audit.overlap(*args)
        self.assertEqual(report["shared"], 63)
        self.assertEqual(report["same_index"], 0)
        self.assertEqual(report["jaccard"], 63 / 65)
        self.assertEqual(report["shared_fraction"], 63 / 64)
        with self.assertRaises(ValueError):
            self.audit.overlap(HUMAN, *args[1:])

    def test_shared_order_b_only_and_native_unchanged(self):
        native = self.reader.model_input(self.x)
        plan = self.audit.plan(self.reader, self.x)
        self.assertEqual(tuple(plan), CONDITIONS)
        self.assertEqual(plan, self.audit.plan(self.reader, self.y))
        self.assertEqual(plan, self.audit.plan(self.reader, dict(self.x, C=[], D=[])))
        self.assertEqual(native, self.reader.model_input(self.x))
        self.assertNotEqual(plan["aligned"][1], plan["native"][1])
        other = self.audit.plan(self.reader, self.u)
        for condition in ("shuffled", "aligned", "common"):
            self.assertEqual(plan[condition][1], other[condition][1])
            a, b = plan[condition]
            report = self.audit.overlap(GIVERS[0], a, HUMAN, b)
            self.assertEqual(report["shared"], 64)
            if condition != "shuffled":
                self.assertEqual(report["same_index"], 64)
        self.assertNotEqual(plan["shuffled"][0], plan["aligned"][0])
        self.assertEqual(plan["shuffled"][1], plan["aligned"][1])
        self.assertNotEqual(plan["shuffled"], self.audit.plan(self.reader, self.x, seed=5)["shuffled"])

    def test_native_b_retention_insufficient_intersection_and_cross_assay(self):
        reader = synthetic_reader(extra=0)
        plan = Alignment(reader.data.var).plan(reader, self.x)
        self.assertEqual(plan["native"][1], plan["aligned"][1])
        # All 64 marmoset and human genes agree, but one is missing in rhesus.
        reader = synthetic_reader(shared=64, extra=0)
        reader.data.var.loc[64, "ortholog"] = ""
        audit = Alignment(reader.data.var)
        self.assertEqual(audit.overlap(GIVERS[0], range(64), HUMAN, range(128, 192))["shared"], 64)
        self.assertEqual(audit.eligible, 63)
        self.assertIsNone(audit.plan(reader, self.x))
        for task in (dict(self.x, modalities=["rna", "protein"]), dict(self.x, B=self.x["A"])):
            with self.assertRaises(ValueError):
                self.audit.plan(self.reader, task)

    def test_common_permutation_and_output_restoration(self):
        plan = self.audit.plan(self.reader, self.x)
        base, common = (plan[k][1] for k in ("aligned", "common"))

        def loss(cols):
            b = self.reader.data.X[self.x["B"]][:, cols].toarray()
            d = self.reader.data.X[self.x["D"]][:, cols].toarray()
            return mmd2(b[:8], d, bandwidth(b)), b[:8]

        original, prediction = loss(base)
        permuted, output = loss(common)
        self.assertAlmostEqual(original, permuted, places=12)
        np.testing.assert_array_equal(restore_order(output, common, base), prediction)
        with self.assertRaises(ValueError):
            restore_order(output, common, plan["native"][1])
