"""Synthetic Modal import and scoring checks. No deployment or private inputs."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from evaluation.gateway import modal_grade as modal
    from evaluation import paired, paired_score
    from evaluation.protocol import digest, encode


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class ModalGradeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.packets = [{"synthetic": i} for i in range(paired.N)]
        self.raw = b"".join(encode(p) + b"\n" for p in self.packets)
        self.matrices = [[[v] * 64 for _ in range(8)] for v in (1, 2)]
        self.traces = [{"prediction": self.matrices[i % 2]} for i in range(paired.N)]
        self.failures = [{"error": "refusal"}] * paired.N
        self.reader = self.enterContext(patch.object(modal.batch, "Reader"))
        self.enterContext(patch.object(paired, "MESSAGES", sha256(self.raw).hexdigest()))
        self.plan = dict(
            stage="modal-paired-preview-v1", release="alpha-003",
            roster_sha256=paired.ROSTER, packets_sha256=paired.MESSAGES,
            grader_sha256=modal.batch.grading_fingerprint(), models={"a": {}, "b": {}},
        )
        (self.folder / "plan.json").write_bytes(encode(self.plan))
        (self.folder / "requests.jsonl").write_bytes(self.raw)

    def test_only_complete_sanitized_traces_can_lock(self):
        for bad in [
            {"error": "pending"}, {"error": "raw response text"}, {"error": "ok"},
            {"prediction": [[1]]}, {"error": "missing", "prediction": self.matrices[0]}, None,
        ]:
            with self.assertRaises(ValueError):
                modal.lock(self.folder, "a", [bad] + self.traces[1:])
        for model, traces in (("a", self.traces[:-1]), ("bad", self.traces)):
            with self.assertRaises(ValueError):
                modal.lock(self.folder, model, traces)
        self.assertFalse(list(self.folder.glob("*.predictions.json")))
        self.reader.assert_not_called()

    def test_missing_or_changed_predictions_block_all_grading(self):
        first = modal.lock(self.folder, "a", self.traces)
        self.assertEqual(first, modal.lock(self.folder, "a", self.traces))
        with self.assertRaisesRegex(ValueError, "replace"):
            modal.lock(self.folder, "a", self.failures)
        with self.assertRaisesRegex(ValueError, "lock.json"):
            modal.grade(self.folder)
        modal.lock(self.folder, "b", self.failures)
        (self.folder / "a.predictions.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Changed"):
            modal.grade(self.folder)
        self.reader.assert_not_called()

    def test_frozen_plan_messages_and_grader(self):
        for model in self.plan["models"]:
            modal.lock(self.folder, model, self.traces)
        plan = self.folder / "plan.json"
        for changes in (
            {"models": {"a": {}}}, {"models": {"../b": {}}},
            {"grader_sha256": "changed"}, {"roster_sha256": "changed"},
        ):
            plan.write_bytes(encode(dict(self.plan, **changes)))
            with self.assertRaises(ValueError):
                modal.grade(self.folder)
        plan.write_bytes(encode(self.plan))
        (self.folder / "requests.jsonl").write_bytes(self.raw + b"\n")
        with self.assertRaisesRegex(ValueError, "Changed Modal requests"):
            modal.grade(self.folder)
        self.reader.assert_not_called()

    def test_single_trial_replays_all_pairs_and_failures(self):
        modal.lock(self.folder, "a", self.traces)
        modal.lock(self.folder, "b", self.failures)
        pairs = []
        for arm, count in paired.ARM_COUNTS.items():
            for i in range(count):
                number = len(pairs)
                keys = tuple(digest(p) for p in self.packets[2 * number:2 * number + 2])
                left, right = [
                    SimpleNamespace(case=SimpleNamespace(matched=dict(target=t, D=[i])))
                    for t in ("X", "Y")
                ]
                pairs.append(paired.Pair(number, arm, "direction", left, right, keys))

        def examples(reader, pairs):
            for p in pairs:
                info = dict(pair=p.number, arm=p.arm, direction=p.direction, donor=p.number)
                yield p, info, {}, self.matrices, self.matrices, 1.0, None, [1.0, 1.0]

        with patch.object(paired, "build", return_value=pairs), patch.object(
            paired, "serialize", return_value=self.raw
        ), patch.object(paired_score, "_examples", side_effect=examples), patch.object(
            modal.batch, "_comparison"
        ) as compare:
            card = modal.grade(self.folder)
            self.assertEqual(len(compare.call_args.args[3]), 1)
            self.assertEqual(card, modal.grade(self.folder))
        self.assertEqual(card["trials"], 1)
        self.assertEqual(card["models"]["a"]["overall"]["solved"], 59)
        failed = card["models"]["b"]["overall"]
        self.assertEqual(failed["outcomes"], {"refusal": 118})
        self.assertEqual(failed["pass_pct"], 0)
        self.assertIsNone(failed["mean_mmd2_valid"])
        self.assertFalse(failed["eligible_for_rank"])
        self.assertEqual(json.loads((self.folder / "scorecard.json").read_text()), card)
        self.assertNotIn("request_sha256", json.dumps(card))
        self.assertTrue((self.folder / "scores.json").exists())
