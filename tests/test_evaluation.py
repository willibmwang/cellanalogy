"""Mechanical controls for staged support, held-out labels and failure accounting."""

from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

try:
    import anndata as ad
    import pandas as pd
    import numpy as np
    from scipy import sparse
except ImportError:
    ad = None

if ad is not None:
    from alpha.build import build
    from alpha.export import Reader
    from evaluation.protocol import assignments, digest, Episode, release_id, reserve_rows
    from evaluation.runner import attempt, collect, AdapterError
    from evaluation.scoring import aggregate, evaluate, score_run
    from evaluation.targets import eligible_pairs, target_score


@unittest.skipIf(ad is None, "Install alpha/requirements.txt first")
class EvaluationTests(unittest.TestCase):
    def test_alpha_003_rename_preserves_only_the_verified_release_identity(self):
        path = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
        card = json.loads(path.read_bytes())
        original = "e83b55531a375693eef932b751a7e2b26a44cc5ba31f8fa8218991cb442c3f79"
        self.assertIn("cellanalogy_alpha.h5ad", card["files"])
        self.assertEqual(release_id({"manifest_sha256": digest(card)}), original)
        card["files"]["episodes.jsonl"] = "0" * 64
        changed = digest(card)
        self.assertNotEqual(changed, original)
        self.assertEqual(release_id({"manifest_sha256": changed}), changed)

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        (cls.root / "staging").mkdir()
        names = ["test_animal", "test_human"]
        for offset, name in enumerate(names):
            labels = (["a"] * 11 + ["b"] * 11 + ["c"] * 10 + ["d"] * 34) * 3
            obs = pd.DataFrame(
                dict(
                    species=["Mouse", "Human"][offset],
                    tissue="example",
                    assay="example",
                    cell_type=labels,
                    donor=np.repeat(["x", "y", "z"], 66),
                    batch="demo",
                ),
                index=list(map(str, range(len(labels)))),
            )
            ids = [f"gene{i}" for i in range(65)]
            matrix = sparse.csr_matrix(np.arange(len(labels) * 65).reshape(-1, 65) % 19 + offset)
            ad.AnnData(matrix, obs=obs, var=pd.DataFrame(dict(symbol=ids), index=ids)).write_h5ad(
                cls.root / "staging" / f"{name}.h5ad"
            )
        build(cls.root, "alpha-001", names)
        cls.data = cls.root / "combined"
        cls.reader = Reader(cls.data)
        cls.tasks = list(cls.reader.tasks())

    def test_support_and_query_boundary(self):
        case = next(assignments(self.tasks, self.reader, "pilot"))
        ep = Episode(self.reader, case)
        support = ep.support()
        self.assertTrue(set(support).isdisjoint({"C", "D", "donor", "target", "anchors", "id", "batch"}))
        self.assertEqual(set(ep.query()), {"C", "instruction"})
        item = self.reader.model_input(case.fixed)
        for k in ["A", "B", "giver", "receiver"]:
            self.assertEqual(support[k], item[k])
        self.assertEqual(ep.query()["C"], item["C"])
        np.testing.assert_array_equal(ep.reference(), self.reader.reference(case.fixed))
        short = Episode(self.reader, case, c_cells=1)
        self.assertEqual(short.support(), support)
        self.assertEqual(short.query()["C"], item["C"][:1])
        reduced = Episode(self.reader, case, context="b")
        self.assertNotIn("A", reduced.support())
        self.assertEqual(reduced.support()["B"], support["B"])
        self.assertEqual(reduced.query(), ep.query())
        # Simulate a changed query and reference without changing either support block.
        changed = dict(case.fixed, C=list(reversed(case.fixed["C"])), D=list(reversed(case.fixed["D"])))
        self.assertEqual(Episode(self.reader, type(case)(changed, changed)).support(), support)

    def test_pilot_catalog_matches_frozen_calls(self):
        import csv
        from evaluation.pilot_catalog import export

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "preview"
            with patch.object(Episode, "reference", side_effect=AssertionError("read D")):
                n = export(self.reader, output)
            with (output / "tasks.csv").open(newline="") as f:
                labels = list(csv.DictReader(f))
            requests = list(map(json.loads, (output / "requests.jsonl").read_text().splitlines()))
        cases = list(assignments(self.tasks, self.reader, "pilot"))
        self.assertEqual((n, len(labels), len(requests)), (len(cases),) * 3)
        for i, (case, row, packet) in enumerate(zip(cases, labels, requests), 1):
            self.assertEqual((int(row["task"]), row["episode_id"]), (i, case.matched["id"]))
            self.assertEqual(row["target_id"], case.matched["target"])
            for side in ("giver", "receiver"):
                self.assertRegex(row[side + "_donor"], r"^D[0-9]{3}$")
            ep = Episode(self.reader, case)
            with patch("evaluation.runner.call", return_value=[]) as call:
                attempt(ep, ep.support(), "stub", 0, ["stub"], 1, in_context=True)
            call.assert_called_once_with(["stub"], "predict", packet, 1)

    def test_masked_column_consistency(self):
        case = next(assignments(self.tasks, self.reader, "pilot"))
        named = Episode(self.reader, case)
        masked = Episode(self.reader, case, visibility="masked")
        self.assertNotIn("tissue", masked.support())
        for key in ("giver", "receiver"):
            self.assertEqual(set(masked.support()[key]), {"width", "modality"})
        for original, other, cols, perm in [
            (named.query()["C"], masked.query()["C"], named.cols, masked.cols),
            (named.support()["A"], masked.support()["A"], named.cols, masked.cols),
            (named.support()["B"], masked.support()["B"], named.dest_cols, masked.dest_cols),
            (named.reference(), masked.reference(), named.dest_cols, masked.dest_cols),
        ]:
            order = [list(cols).index(c) for c in perm]
            self.assertNotEqual(order, list(range(len(order))))
            np.testing.assert_array_equal(np.asarray(original)[:, order], other)

    def test_adapter_never_receives_future_rows_at_fit(self):
        ep = Episode(self.reader, next(assignments(self.tasks, self.reader, "pilot")))
        order = []

        def fake(command, phase, packet, timeout):
            order.append(phase)
            if phase == "fit":
                self.assertNotIn("C", packet)
                return {"frozen": [1, 2]}
            self.assertEqual(packet, dict(state={"frozen": [1, 2]}, query=ep.query()))
            return [[0] * 64] * 8

        with patch("evaluation.runner.call", side_effect=fake):
            trace = attempt(ep, ep.support(), "demo", 0, ["demo"], 1)
        self.assertEqual(order, ["fit", "generate"])
        self.assertIn("fit_sha256", trace)
        with patch("evaluation.runner.call", side_effect=AdapterError("fit_timeout")), patch.object(
            ep, "query", side_effect=AssertionError("C revealed before fit")
        ):
            trace = attempt(ep, ep.support(), "demo", 0, ["demo"], 1)
        self.assertEqual(trace["error"], "fit_timeout")

    def test_calibration_and_swaps(self):
        extra = reserve_rows(self.reader, self.tasks)
        used = {i for t in self.tasks for r in "ABCD" for i in t[r]}
        for rows in extra.values():
            self.assertEqual(len(set(rows)), 8)
            self.assertTrue(used.isdisjoint(rows))
        ref = np.ones((8, 2))
        matched = {"prediction": [[1, 1]] * 8}
        other = {"prediction": [[2, 2]] * 8}
        args = (ref, {"B": [[2, 2]] * 32}, 1.0, 1.0, 0.5)
        self.assertGreater(evaluate(matched, other, *args)["swap_gain"], 0)
        self.assertLess(evaluate(other, matched, *args)["swap_gain"], 0)
        self.assertEqual(evaluate(matched, matched, *args)["swap_win"], 0.5)
        bad = evaluate({}, matched, *args)
        self.assertEqual((bad["valid"], bad["win_vs_copy"], bad["swap_pair_valid"]), (0, 0, 0))

    def test_equal_donor_weight(self):
        rows = [
            dict(
                model="test",
                direction="one",
                task=str(i),
                donor=d,
                target=t,
                valid=1,
                real_energy=1,
                energy=e,
            )
            for i, (d, t, e) in enumerate([("a", "x", 0)] * 5 + [("a", "y", 4), ("b", "x", 10)])
        ]
        report, _ = aggregate(pd.DataFrame(rows))
        self.assertEqual(report.energy.iloc[0], 6)

    def test_frozen_mode_sends_one_stateless_request(self):
        ep = Episode(
            self.reader, next(assignments(self.tasks, self.reader, "pilot")), visibility="masked"
        )
        with patch("evaluation.runner.call", return_value=[[0] * 64] * 8) as model:
            trace = attempt(ep, ep.support(), "frozen", 0, ["demo"], 1, True)
        self.assertEqual(model.call_count, 1)
        _, phase, packet, _ = model.call_args.args
        self.assertEqual(phase, "predict")
        self.assertIn("request_sha256", trace)
        system, user = packet["messages"]
        self.assertEqual(system["role"], "system")
        item = json.loads(user["content"])
        self.assertTrue({"C", "D", "id", "donor", "target", "tissue"}.isdisjoint(item["support"]))
        self.assertEqual(item["query"], {"C": ep.query()["C"]})

    def test_identical_support_target_pairing(self):
        x, y = np.ones((8, 64)), np.zeros((8, 64))
        self.assertEqual(target_score(x, y, x, y)["target_win"], 1)
        self.assertEqual(target_score(x, y, y, x)["target_win"], 0)
        self.assertEqual(target_score(x, x, x, y)["target_win"], 0.5)
        self.assertEqual(target_score(None, y, x, y)["valid"], 0)
        # Two eligible conditional targets must share support in three distinct donors.
        tasks = [t for t in self.tasks if t["receiver"] == "test_human"]
        others = [dict(t, target="fifth") for t in tasks]
        donors = self.reader.data.obs.donor.tolist()
        self.assertEqual(len(list(eligible_pairs(tasks + others, donors))), 1)
        self.assertFalse(list(eligible_pairs(tasks + others[:2], donors)))
        others[-1]["B"] = list(reversed(others[-1]["B"]))
        self.assertFalse(list(eligible_pairs(tasks + others, donors)))

    def test_replay_and_tampering(self):
        path = self.root / "run"
        collect(path, suite="donor", root=self.data)
        report = score_run(path, root=self.data)
        self.assertTrue((report.assigned == 3).all())
        self.assertTrue((report.swap_pair_valid == 1).all())
        self.assertEqual(report.set_index("model").loc["resample-b", "win_vs_copy"], 0.5)
        self.assertEqual(report.set_index("model").loc["zero", "swap_gain"], 0)
        scores = (path / "by_direction.csv").read_bytes()
        score_run(path, root=self.data)
        self.assertEqual(scores, (path / "by_direction.csv").read_bytes())
        with self.assertRaises(FileExistsError):
            collect(path, root=self.data)
        with (path / "predictions.jsonl.gz").open("ab") as f:
            f.write(b"unexpected")
        with self.assertRaisesRegex(ValueError, "log changed"):
            score_run(path, root=self.data)
