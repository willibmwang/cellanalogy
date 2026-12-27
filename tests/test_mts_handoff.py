"""Offline integration checks for the M1 organizer-to-evaluator boundary."""

from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.mts_handoff import check_handoff, verify
from tools.mts_minjun_cortex import GIVERS
from tools.mts_minjun_index import mapping_rows

try:
    import anndata
except ImportError:
    anndata = None


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.cortex = dict(
            cortex_pairs_entering=57, pairs_excluded_for_spare_cells=0, unmatched_source_pairs=21,
            comparisons_excluded_by_donor_floor=0, retained_comparisons=18,
            retained_source_pairs=36, distinct_requests=72, handoff_requests=72,
        )
        # Unequal arm sizes make an unweighted average of the three rates fail.
        arms = {}
        for arm, n, offset in (("animal-human", 24, 1), ("human-human", 23, 0),
                               ("cross-assay", 12, -2)):
            arms[arm] = {
                "independent-b": dict(pairs=n, task_proportional_pass_pct=16.86 + offset),
                "real": dict(pairs=n, task_proportional_pass_pct=96.78 + offset),
            }
        arms["human-human"]["first-eight-c"] = dict(pairs=23)
        arms["human-human"]["copy-c"] = dict(task_proportional_pass_pct=81.35, balanced_pass_pct=84.63)
        self.controls = dict(
            arms=arms, mixed=dict(task_proportional_pass_pct=42.44), preview_pairs=59,
            arm_checks_passed=True, repetitions_for_sampled_controls=100, first_eight_human_passes=19,
        )

    def test_weighted_targets_and_exit_status(self):
        with redirect_stdout(StringIO()):
            verify(self.cortex, self.controls)
            for report, name in (
                (self.cortex, "handoff_requests"),
                (self.cortex, "unmatched_source_pairs"),
                (self.controls, "first_eight_human_passes"),
                (self.controls, "arm_checks_passed"),
            ):
                with self.subTest(field=name), patch.dict(report, {name: 0}):
                    with self.assertRaises(SystemExit):
                        verify(self.cortex, self.controls)
            for method in ("independent-b", "real"):
                stats = self.controls["arms"]["animal-human"][method]
                with self.subTest(method=method), patch.dict(stats, task_proportional_pass_pct=0):
                    with self.assertRaisesRegex(SystemExit, method):
                        verify(self.cortex, self.controls)


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt to exercise the grader")
class HandoffTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        import pandas as pd
        from scipy.sparse import csr_matrix
        from evaluation.pilot_catalog import request_packet
        from evaluation.protocol import Case, Episode, digest

        # Two animal blocks with 32 anchors and two queries each. The human block
        # has 32 anchors and two groups of eight reference and eight spare cells.
        receiver = "mtg_human"
        obs = pd.DataFrame(dict(
            source=[source for source in (*GIVERS, receiver) for _ in range(64)],
            donor="toy", unit="toy", tissue="cortex",
            cell_type=(["a"] * 11 + ["b"] * 11 + ["c"] * 10 + ["x"] * 16 + ["y"] * 16) * 3,
            partition=["context"] * 160 + (["reference"] * 8 + ["context"] * 8) * 2,
        ))
        counts = csr_matrix(np.random.default_rng(7).integers(0, 6, (192, 64)))

        def panel(task, side, size):
            names = [str(i) for i in range(size)]
            spec = dict(species=task["receiver" if side else "giver"], assay="toy",
                        modality="rna", feature_names=names, feature_ids=names)
            return spec, counts, np.arange(size)

        self.tasks = {}
        self.reader = SimpleNamespace(data=SimpleNamespace(obs=obs), panel=panel,
                                      tasks=lambda: iter(self.tasks.values()))
        pairs = []
        for i, giver in enumerate(GIVERS):
            keys = []
            for j, target in enumerate(("x", "y")):
                start = i * 64
                task = dict(
                    track="species", giver=giver, receiver=receiver, modalities=["rna", "rna"],
                    anchors=["a", "b", "c"], target=target,
                    A=list(range(start, start + 32)), B=list(range(128, 160)),
                    C=list(range(start + 32 + j * 16, start + 48 + j * 16)),
                    D=list(range(160 + j * 16, 168 + j * 16)),
                )
                ep = Episode(self.reader, Case(task, task))
                key = digest(request_packet(ep))
                self.tasks[key] = task
                keys.append(key)
            pairs.append(SimpleNamespace(giver=giver, requests=tuple(keys)))
        self.rows = list(mapping_rows([pairs], digest))

    def test_round_trip_and_changed_packet(self):
        self.assertEqual(check_handoff(self.reader, self.tasks, reversed(self.rows)), 4)
        self.tasks[self.rows[0]["first"]]["C"].reverse()
        with self.assertRaisesRegex(ValueError, "full packet"):
            check_handoff(self.reader, self.tasks, self.rows)

    def test_reject_leakage_or_missing_giver(self):
        with self.assertRaisesRegex(ValueError, "mapping fields"):
            check_handoff(self.reader, self.tasks, [dict(self.rows[0], D=[])])
        with self.assertRaisesRegex(ValueError, "Missing giver"):
            check_handoff(self.reader, self.tasks, self.rows[:1])
