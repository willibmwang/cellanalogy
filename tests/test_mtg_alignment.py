"""Exercise the M3 preflight and the optional positional control with invented data."""

from dataclasses import replace
import json
import unittest

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    import pandas as pd
    from scipy.sparse import vstack

    from evaluation.feature_alignment import GIVERS
    from test_feature_alignment import synthetic_reader
    from tools.mtg_alignment import investigate
    from tools.mts_minjun_cortex import CortexPair


def cohort(n=3, **kwargs):
    reader = synthetic_reader(**kwargs)
    # Give each receiver its own, disjoint block of synthetic rows.
    obs = reader.data.obs
    reader.data.obs = pd.concat([obs.assign(donor=f"private-{i}") for i in range(n)],
                                ignore_index=True)
    reader.data.X = vstack([reader.data.X] * n, format="csr")
    tasks, matches = {}, []
    for i in range(n):
        group = []
        for giver in GIVERS:
            keys = []
            for task in reader.tasks():
                if task["giver"] != giver:
                    continue
                key = f"private-{i}-{task['id']}"
                keys.append(key)
                tasks[key] = dict(task, **{k: [v + i * len(obs) for v in task[k]] for k in "ABCD"})
            first, second = (tasks[k] for k in keys)
            panel = reader.panel(first, 1, 64)[0]
            group.append(CortexPair(giver, f"{giver}-{i}", f"private-{i}", tuple(first["anchors"]),
                                    ("X", "Y"), tuple(first["B"]),
                                    (tuple(first["D"]), tuple(second["D"])),
                                    tuple(panel["feature_ids"]), tuple(keys)))
        matches.append(tuple(group))
    return reader, tasks, matches


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class CortexComparisonTests(unittest.TestCase):
    def test_preflight_no_target_expression_and_recheck_donor_floor(self):
        reader, tasks, matches = cohort(extra=0)
        for task in tasks.values():
            del task["C"], task["D"]
        report = investigate(reader, tasks, matches)
        self.assertEqual(report["fixed_receiver_comparisons"], 3)
        self.assertNotIn("copy_control", report)
        report = investigate(reader, tasks, matches[:2])
        self.assertEqual(report["excluded_donor_floor"], 2)
        self.assertEqual(report["retained_comparisons"], 0)
        left, right = matches[0]
        with self.assertRaisesRegex(ValueError, "receiver match"):
            investigate(reader, tasks, [(left, replace(right, receiver_donor="another"))])

    def test_insufficient_mapping_withholds_outcome(self):
        result = investigate(*cohort(shared=63), run_control=True)
        self.assertEqual(result["excluded_insufficient_mapping"], 3)
        self.assertEqual(result["copy_control"], {})
        self.assertEqual(result["donor_specific_claim"], "withheld")

    def test_controls_use_identical_receiver_panels_and_never_export_identities(self):
        reader, tasks, matches = cohort()
        result = investigate(reader, tasks, matches, run_control=True)
        self.assertNotIn("private-", json.dumps(result, allow_nan=False))
        self.assertEqual(result["unchanged_receiver_supports"], 0)
        self.assertEqual(result["retained_comparisons"], 3)
        left, right = [result["copy_control"][g] for g in GIVERS]
        self.assertEqual(left["methods"]["stratified_b"], right["methods"]["stratified_b"])
        for item in (left, right):
            self.assertTrue(item["common_permutation_loss_preserved"])
            self.assertEqual(item["methods"]["stratified_b"]["attempts"], 300)
            self.assertEqual(item["methods"]["aligned"]["attempts"], 3)
            self.assertEqual(item["methods"]["shuffled"]["attempts"], 3)
