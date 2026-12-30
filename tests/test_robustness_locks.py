"""Exercise the real lock verifiers with synthetic stages and no provider access."""

from contextlib import redirect_stdout
from dataclasses import replace
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from evaluation import paired, paired_score
    from evaluation.gateway import modal_grade, paired_batch as batch
    from evaluation.gateway.robustness import load_verified
    from evaluation.protocol import digest, encode
    from test_paired_batch import approve_mock_stage, fake_client, response
    from test_paired_score import fixture, matrix
    from tools.paired_robustness import main


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class VerifiedReplayTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory())) / "stage"
        self.model = batch.DEFAULT_MODELS[0]
        self.reader, pairs, _ = fixture()
        # Wire order is Y then X, deliberately different from grading order.
        packets = [{"toy": t} for t in ("Y", "X")]
        self.raw = b"".join(encode(p) + b"\n" for p in packets)
        self.pairs = [replace(pairs[0], keys=tuple(map(digest, reversed(packets))))]
        self.open = self.enterContext(patch.object(batch, "Reader", return_value=self.reader))
        self.enterContext(patch.object(paired, "build", return_value=self.pairs))
        self.serialize = self.enterContext(patch.object(paired, "serialize", return_value=self.raw))
        self.enterContext(patch.object(paired, "N", 2))
        self.enterContext(patch.object(paired, "MESSAGES", sha256(self.raw).hexdigest()))
        self.enterContext(patch.object(batch.pilot, "messages", return_value=("system", "user")))
        controls = {"summary": {"passed": True}}
        self.enterContext(patch.object(paired_score, "controls", return_value=controls))

    def native(self, trials=1):
        batch.prepare(self.folder, [self.model], trials=trials)
        paths = [self.folder] if trials == 1 else batch._trial_dirs(self.folder)
        for i, path in enumerate(paths):
            approve_mock_stage(path)
            _, ids, _ = batch.verify(path)
            client = fake_client(self.model)
            client.create.return_value["id"] = client.status.return_value["id"] = f"batch_{i}"
            client.results.return_value = [
                response(client.provider, self.model, ids[j], 2 - j) for j in range(2 - i % 2)
            ]
            with redirect_stdout(StringIO()):
                batch.run(path, "submit", client)
                batch.run(path, "collect", client)
        self.open.reset_mock()
        return paths

    def modal(self):
        self.folder.mkdir(mode=0o700)
        plan = dict(stage="modal-paired-preview-v1", release="alpha-003", models={"a": {}, "b": {}},
                    roster_sha256=paired.ROSTER, packets_sha256=paired.MESSAGES,
                    grader_sha256=batch.grading_fingerprint())
        (self.folder / "plan.json").write_bytes(encode(plan))
        (self.folder / "requests.jsonl").write_bytes(self.raw)
        modal_grade.lock(self.folder, "a", [{"prediction": matrix(8, n)} for n in (2, 1)])
        modal_grade.lock(self.folder, "b", [{"error": "refusal"}] * 2)

    def replay(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}

        before = snapshot()
        reader, pairs, trials = load_verified(self.folder)
        self.assertIs(reader, self.reader)
        self.assertIs(pairs, self.pairs)
        self.assertEqual(snapshot(), before)
        return trials

    def test_single_native_ignores_stale_score_artifacts(self):
        self.native()
        (self.folder / "scores.json").write_text("{}")
        trial, = self.replay()
        self.assertEqual(trial[self.model]["rows"][0]["passed"], 1)

    def test_command_replays_locked_series_without_writing_or_printing_keys(self):
        self.native(3)
        before = {p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}
        with redirect_stdout(StringIO()) as output:
            main(["--stage", str(self.folder), "--json"])
        report = json.loads(output.getvalue())
        self.assertEqual(report["source"], "alpha-003-locked")
        self.assertEqual(report["trials"], 3)
        result = report["models"][self.model]
        self.assertIsNone(result["diagnostic_rank"])
        self.assertEqual(result["overall"]["complete"], 2)
        self.assertAlmostEqual(result["overall"]["pass_pct"]["original"], 200 / 3)
        for key in self.pairs[0].keys:
            self.assertNotIn(key, output.getvalue())
        self.assertEqual(before, {p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()})

    def test_native_score_requires_stratified_b_and_preserves_frozen_card(self):
        self.native(3)
        report = self.folder / "robustness-v2.json"
        original = batch.report(self.folder)
        payload = json.loads(report.read_bytes())
        self.assertEqual(payload["scorecard_sha256"], digest(original))
        self.assertEqual(payload["controls"]["stratified_b"]["overall"]["complete"], 100)
        self.assertEqual(payload["donor_specific_claim"], "withheld")
        self.assertEqual(payload["rank_stability"]["status"], "insufficient")
        self.assertNotIn("rank_stability", original)
        self.assertEqual(batch.report(self.folder), original)
        report.write_text("{}")
        with self.assertRaisesRegex(ValueError, "different comparison"):
            batch.report(self.folder)
        self.assertEqual(json.loads((self.folder / "scorecard.json").read_bytes()), original)

    def test_modal_requires_both_stratified_controls_before_new_card(self):
        self.modal()
        from evaluation import paired_robustness

        original = paired_robustness._controls

        def without_stratified(*args):
            results = original(*args)
            del results["stratified_b"]
            return results

        with patch.object(paired_robustness, "_controls", side_effect=without_stratified):
            with self.assertRaisesRegex(ValueError, "mandatory Stratified B"):
                modal_grade.grade(self.folder)
        self.assertFalse((self.folder / "scorecard.json").exists())
        card = modal_grade.grade(self.folder)
        report = json.loads((self.folder / "robustness-v2.json").read_bytes())
        self.assertEqual(report["scorecard_sha256"], digest(card))
        self.assertEqual(report["models"]["a"]["overall"]["gain_over_stratified_b_pp"]["mean_100"], 100)
        self.assertEqual(report["models"]["b"]["overall"]["gain_over_stratified_b_pp"]["mean_100"], 0)

    def test_native_series_preserves_missing_answers_and_order(self):
        paths = self.native(3)
        with self.assertRaisesRegex(ValueError, "series root"):
            load_verified(paths[0])
        self.open.assert_not_called()
        rows = [trial[self.model]["rows"][0] for trial in self.replay()]
        self.assertEqual([r["passed"] for r in rows], [1, 0, 1])
        self.assertEqual(rows[1]["targets"][0]["status"], "missing")

    def test_last_bad_lock_or_missing_trial_blocks_reader(self):
        last = self.native(3)[-1]
        (last / f"{self.model}.predictions.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "changed predictions"):
            load_verified(self.folder)
        (last / "plan.json").unlink()
        with self.assertRaisesRegex(ValueError, "plan.json"):
            load_verified(self.folder)
        self.open.assert_not_called()

    def test_corrupt_series_manifest_blocks_reader(self):
        self.native(3)
        (self.folder / "series.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Paired plan changed"):
            load_verified(self.folder)
        self.open.assert_not_called()

    def test_modal_verifies_every_model_before_opening_reader(self):
        self.modal()
        trial, = self.replay()
        self.assertEqual(trial["a"]["summary"]["solved"], 1)
        self.assertEqual(trial["b"]["summary"]["valid_inputs"], 0)
        self.open.reset_mock()
        (self.folder / "b.lock.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "prediction lock"):
            load_verified(self.folder)
        self.open.assert_not_called()

    def test_changed_grader_or_requests_blocks_reader(self):
        self.native()
        with patch.object(batch, "grading_fingerprint", return_value="new"):
            with self.assertRaisesRegex(ValueError, "Grader changed"):
                load_verified(self.folder)
        (self.folder / "requests.jsonl").write_bytes(self.raw + b"\n")
        with self.assertRaisesRegex(ValueError, "message digest"):
            load_verified(self.folder)
        self.open.assert_not_called()

    def test_changed_roster_blocks_scoring(self):
        self.modal()
        self.serialize.return_value = b"changed"
        score = self.enterContext(patch.object(paired_score, "score"))
        with self.assertRaisesRegex(ValueError, "roster"):
            load_verified(self.folder)
        score.assert_not_called()
