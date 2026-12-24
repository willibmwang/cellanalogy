from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import unittest

from evaluation.worker import fit, generate, predict


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.item = dict(id="one", B=[[i, i + 1] for i in range(32)], output_shape=[8, 2])

    def test_resampling_holds_across_controls(self):
        rows = predict(self.item, "resample-b", seed=4)
        self.assertEqual(len(rows), 8)
        self.assertEqual(len(set(map(tuple, rows))), 8)
        self.assertTrue(all(row in self.item["B"] for row in rows))
        other = dict(self.item, id="two", A=[[123]], C=[[45]])
        self.assertEqual(rows, predict(other, "resample-b", seed=4))
        self.assertNotEqual(rows, predict(other, "resample-b", seed=5))

    def test_constant_comparators(self):
        self.assertEqual(predict(self.item, "mean-b"), [[16, 16]] * 8)
        self.assertEqual(predict(self.item, "zero"), [[0, 0]] * 8)

    def test_fit_rejects_target_and_reference(self):
        for field in ("C", "D"):
            with self.assertRaises(ValueError):
                fit({**self.item, field: [[0, 0]]}, "mean-b")

    @unittest.skipUnless(find_spec("numpy"), "Install NumPy for Poisson comparators")
    def test_fit_freezes_all_anchor_blocks_before_query(self):
        support = dict(
            self.item,
            anchor_block_sizes=[11, 11, 10],
            A=[[0]] * 11 + [[35]] * 11 + [[80]] * 10,
            B=[[40, 0]] * 11 + [[0, 40]] * 11 + [[40, 40]] * 10,
        )
        frozen = json.dumps(fit(support, "poisson-abc", seed=2))
        state = json.loads(frozen)
        self.assertEqual(state["rates"], [[40, 0], [0, 40], [40, 40]])
        self.assertEqual(len(state["centers"]), 3)
        self.assertTrue(set(state).isdisjoint({"A", "B", "C", "D", "id"}))
        support["B"][0][0] = 1234
        x = generate(state, {"C": [[0]] * 16})
        y = generate(state, {"C": [[35]] * 16})
        self.assertTrue(all(a > 0 and b == 0 for a, b in x))
        self.assertTrue(all(a == 0 and b > 0 for a, b in y))
        self.assertEqual(json.dumps(state), frozen)

    @unittest.skipUnless(find_spec("numpy"), "Install NumPy for Poisson comparators")
    def test_poisson_block_transfer_and_seeds(self):
        item = dict(
            self.item,
            anchor_block_sizes=[11, 11, 10],
            A=[[0]] * 11 + [[35]] * 11 + [[80]] * 10,
            C=[[12]] * 16,
            B=[[40, 0]] * 11 + [[0, 40]] * 11 + [[40, 0]] * 10,
        )
        # The second block is closest in log1p space, the first in raw counts.
        selected = predict(item, "poisson-abc", seed=2)
        self.assertEqual(len(selected), 8)
        self.assertTrue(all(x == 0 and y > 0 for x, y in selected))
        pooled = predict(item, "poisson-b", seed=2)
        self.assertTrue(all(x > 0 and y > 0 for x, y in pooled))
        self.assertEqual(pooled, predict(dict(item, id="two", A=None), "poisson-b", seed=2))
        self.assertNotEqual(pooled, predict(item, "poisson-b", seed=3))
        same = dict(item, B=[[12, 18]] * 32)
        self.assertEqual(predict(same, "poisson-b"), predict(same, "poisson-abc"))
        with self.assertRaises(ValueError):
            predict(dict(item, A=None), "poisson-abc")

    def test_malformed_input(self):
        with self.assertRaises(ValueError):
            predict(dict(self.item, output_shape=[8, 3]), "mean-b")
        with self.assertRaises(ValueError):
            predict(self.item, "unknown")

    def test_standalone_worker(self):
        script = Path(__file__).resolve().parents[1] / "evaluation" / "worker.py"
        run = subprocess.run(
            [sys.executable, "-I", str(script), "--method", "resample-b", "--seed", "4"],
            input=json.dumps(self.item),
            text=True,
            check=True,
            capture_output=True,
        )
        self.assertEqual(json.loads(run.stdout), predict(self.item, "resample-b", seed=4))
        self.assertEqual(run.stderr, "")

    def test_two_process_cli(self):
        script = Path(__file__).resolve().parents[1] / "evaluation" / "worker.py"
        command = [sys.executable, "-I", str(script), "--phase"]
        state = subprocess.check_output(
            command + ["fit", "--method", "mean-b"], input=json.dumps(self.item), text=True
        )
        packet = {"state": json.loads(state), "query": {"C": [[12]] * 16}}
        rows = subprocess.check_output(command + ["generate"], input=json.dumps(packet), text=True)
        self.assertEqual(json.loads(rows), predict(self.item, "mean-b"))
