"""Offline native Batch validation. Clients are doubles and replies are synthetic."""

from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from alpha import ROOT
    from evaluation.gateway import paired_batch as batch
    from evaluation.protocol import digest, encode


def response(provider, model, key, n):
    text = json.dumps([[n] * 64 for _ in range(8)])
    message = dict(model=model, usage=dict(input_tokens=100, output_tokens=1025))
    if provider == "openai":
        message.update(
            status="completed",
            output=[dict(type="message", content=[dict(type="output_text", text=text)])],
        )
        return dict(custom_id=key, response=dict(status_code=200, body=message))
    message.update(stop_reason="end_turn", content=[dict(type="text", text=text)])
    return dict(custom_id=key, result=dict(type="succeeded", message=message))


def fake_client(model):
    provider = batch.PROVIDER[model]
    client = Mock(provider=provider)
    client.upload.return_value = "file_mock"
    client.create.return_value = dict(id="batch_mock", status="in_progress")
    client.status.return_value = dict(
        id="batch_mock", status="completed" if provider == "openai" else "ended"
    )
    return client


def approve_mock_stage(folder):
    path = folder / "approval.json"
    approval = json.loads(path.read_text())
    approval.update(
        spending_approved=True, data_release_approved=True, approval_ref="offline mock", usd_cap=31
    )
    batch.pilot.write(path, approval)


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class TransportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "paired"
        self.raw = b"".join(encode({"demo": i}) + b"\n" for i in range(batch.paired.N))
        for p in (
            patch.object(batch, "Reader"),
            patch.object(batch.paired, "build"),
            patch.object(batch.paired, "serialize", return_value=self.raw),
            patch.object(batch.paired, "MESSAGES", sha256(self.raw).hexdigest()),
            patch.object(batch.pilot, "messages", return_value=("instruction", "query")),
            patch.object(
                batch.paired_score, "controls", return_value={"summary": {"passed": True}}
            ),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.manifest = batch.prepare(self.folder)

    def test_new_stage_disabled_and_bound_to_exact_plan(self):
        client = fake_client(batch.DEFAULT_MODELS[0])
        self.assertEqual(self.manifest["reserved_micro"], 30075840)
        self.assertEqual(batch.verify(self.folder)[2], self.manifest)
        path = self.folder / "approval.json"
        original = json.loads(path.read_text())
        self.assertEqual(original["usd_cap"], 0)
        self.assertFalse(original["spending_approved"] or original["data_release_approved"])
        approve_mock_stage(self.folder)
        valid = json.loads(path.read_text())
        for edits in (
            original,
            {"plan_sha256": "old"},
            {"usd_cap": 30},
            {"data_release_approved": False},
            {"spending_approved": False},
            {"approval_ref": ""},
        ):
            batch.pilot.write(path, dict(valid, **edits))
            with self.assertRaises(ValueError):
                batch.run(self.folder, "submit", client)
        batch.pilot.write(path, valid)
        (self.folder / "requests.jsonl").write_bytes(self.raw + b" ")
        with self.assertRaises(ValueError):
            batch.run(self.folder, "submit", client)
        client.upload.assert_not_called()
        client.create.assert_not_called()

    def test_wrong_plan_or_failed_controls(self):
        raw, ids, _ = batch.verify(self.folder)
        for selected in [[], ["claude-haiku-5-5"], ["gpt-6-luna"], [batch.DEFAULT_MODELS[0]] * 2]:
            with self.assertRaises(ValueError):
                batch.plan(raw, ids, selected, {"passed": True})
        with self.assertRaises(ValueError):
            batch.pilot.payload("openai", batch.DEFAULT_MODELS[0], raw, ids)
        with self.assertRaises(FileExistsError):
            batch.prepare(self.folder)
        batch.pilot.write(self.folder / "controls.json", {"passed": False})
        with self.assertRaises(ValueError):
            batch.verify(self.folder)
        batch.pilot.write(
            self.folder / "plan.json", batch.plan(raw, ids, batch.DEFAULT_MODELS, {"passed": False})
        )
        with self.assertRaisesRegex(ValueError, "controls"):
            batch.verify(self.folder)

    def test_stage_mutation(self):
        path = self.folder / "ids.json"
        ids = json.loads(path.read_text())
        batch.pilot.write(path, ids[::-1])
        with self.assertRaises(ValueError):
            batch.verify(self.folder)
        batch.pilot.write(path, [ids[0]] * batch.paired.N)
        with self.assertRaises(ValueError):
            batch.verify(self.folder)

    def test_series_is_bound_to_three_fresh_plans(self):
        root = self.folder.parent / "series"
        manifest = batch.prepare(root, trials=3)
        self.assertEqual(manifest["reserved_micro"], 3 * self.manifest["reserved_micro"])
        trials = batch._trial_dirs(root)
        self.assertEqual(len(batch._verify_trials(root)[1]), 3)
        with self.assertRaisesRegex(ValueError, "series root"):
            batch.grade(trials[0])
        with self.assertRaisesRegex(ValueError, "series root"):
            batch.report(trials[0])
        client = fake_client(batch.DEFAULT_MODELS[0])
        with self.assertRaisesRegex(ValueError, "approval"):
            batch.run(trials[0], "submit", client)
        approve_mock_stage(trials[0])
        (root / "series.json").unlink()
        with self.assertRaisesRegex(ValueError, "series.json"):
            batch.run(trials[0], "submit", client)
        with self.assertRaisesRegex(ValueError, "series.json"):
            batch.report(trials[0])
        client.create.assert_not_called()
        with self.assertRaises(ValueError):
            batch.prepare(root.parent / "two", trials=2)

    def test_series_requires_all_locks_and_distinct_provider_jobs(self):
        root = self.folder.parent / "series"
        model = batch.DEFAULT_MODELS[0]
        batch.prepare(root, [model], trials=3)
        for i, trial in enumerate(batch._trial_dirs(root)):
            approve_mock_stage(trial)
            _, ids, _ = batch.verify(trial)
            client = fake_client(model)
            # Repeat the second job ID in the third trial.
            job = "job_" + str(min(i, 1))
            client.create.return_value["id"] = client.status.return_value["id"] = job
            client.results.return_value = [response(client.provider, model, ids[0], 2)]
            with redirect_stdout(io.StringIO()):
                batch.run(trial, "submit", client)
                batch.run(trial, "collect", client)
            with patch.object(batch, "_grade_trial") as grade, self.assertRaisesRegex(
                ValueError, "receipt" if i < 2 else "repeated provider batch"
            ):
                batch.report(root)
            grade.assert_not_called()
        self.assertFalse((root / "scorecard.json").exists())

    def test_series_scores_all_trials_and_preserves_earlier_reports(self):
        root = self.folder.parent / "series"
        model = batch.DEFAULT_MODELS[0]
        batch.prepare(root, [model], trials=3)
        for i, trial in enumerate(batch._trial_dirs(root)):
            approve_mock_stage(trial)
            _, ids, _ = batch.verify(trial)
            client = fake_client(model)
            client.create.return_value["id"] = client.status.return_value["id"] = f"job_{i}"
            client.results.return_value = [response(client.provider, model, ids[0], i)]
            with redirect_stdout(io.StringIO()):
                batch.run(trial, "submit", client)
                batch.run(trial, "collect", client)

        def fake_score(reader, pairs, predictions):
            targets = [
                dict(request_sha256=k, valid=False, status="missing", within_10pct=False)
                for k in list(predictions)[:2]
            ]
            row = dict(pair=1, arm="test", direction="d", donor=1, passed=0, valid=False,
                       targets=targets)
            return dict(rows=[row])

        with patch.object(batch.paired_score, "score", side_effect=fake_score), patch.object(
            batch.paired_score, "add_ranks"
        ), patch.object(batch, "_comparison") as compare:
            card = batch.report(root)
            self.assertEqual(len(compare.call_args.args[3]), 3)
            self.assertEqual(card["trials"], 3)
            self.assertEqual(card["models"][model]["overall"]["pair_attempts"], 3)
            self.assertEqual(card, batch.report(root))
            (root / "scorecard.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "different scorecard"):
                batch.report(root)

    def test_interrupted_submit_not_retried(self):
        client = fake_client(batch.DEFAULT_MODELS[0])
        approve_mock_stage(self.folder)
        client.create.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            batch.run(self.folder, "submit", client)
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            batch.run(self.folder, "submit", client)
        client.create.assert_called_once()
        client.upload.assert_called_once()

    def test_incomplete_download_can_be_collected_without_resubmission(self):
        model = batch.DEFAULT_MODELS[0]
        client = fake_client(model)
        approve_mock_stage(self.folder)
        _, ids, _ = batch.verify(self.folder)
        with redirect_stdout(io.StringIO()):
            batch.run(self.folder, "submit", client)
            client.results.return_value = []
            with self.assertRaisesRegex(ValueError, "Incomplete result download"):
                batch.run(self.folder, "collect", client)
            path = self.folder / f"{model}.predictions.json"
            self.assertFalse(path.exists())
            client.status.return_value["request_counts"] = dict(completed=2)
            client.results.return_value = [response(client.provider, model, ids[0], 1)]
            with self.assertRaisesRegex(ValueError, "Incomplete result download"):
                batch.run(self.folder, "collect", client)
            client.results.return_value.append(response(client.provider, model, ids[1], 2))
            batch.run(self.folder, "collect", client)
            self.assertTrue(path.is_file())
            client.create.assert_called_once()

    def test_grader_lock_blocks_submit_and_score_but_not_retrieval(self):
        client = fake_client(batch.DEFAULT_MODELS[0])
        approve_mock_stage(self.folder)
        with patch.object(batch, "grading_fingerprint", return_value="different"):
            with self.assertRaisesRegex(ValueError, "Grader changed"):
                batch.run(self.folder, "submit", client)
            with self.assertRaisesRegex(ValueError, "Grader changed"):
                batch.grade(self.folder)
            with redirect_stdout(io.StringIO()):
                batch.run(self.folder, "collect", client)
            client.upload.assert_not_called()

    def test_locked_models_reorder_failures_and_tampering(self):
        _, ids, _ = batch.verify(self.folder)
        approve_mock_stage(self.folder)
        with redirect_stdout(io.StringIO()):
            for i, model in enumerate(batch.DEFAULT_MODELS):
                client = fake_client(model)
                batch.run(self.folder, "submit", client)
                batch.run(self.folder, "submit", client)
                client.create.assert_called_once()
                client.results.return_value = [
                    response(client.provider, model, ids[1], 4),
                    response(client.provider, model, ids[0], 9),
                ]
                batch.run(self.folder, "collect", client)
                batch.run(self.folder, "collect", client)
                client.results.assert_called_once()
                if i == 0:
                    with self.assertRaises(ValueError):
                        batch.grade(self.folder)
        with patch.object(batch.paired_score, "add_ranks"), patch.object(
            batch.paired_score, "score", return_value={"summary": {}, "rows": []}
        ) as grader:
            batch.grade(self.folder)
            self.assertEqual(grader.call_count, 2)
            received = grader.call_args.args[2]
            self.assertEqual(received[digest({"demo": 0})]["prediction"][0][0], 9)
            self.assertEqual(received[digest({"demo": 2})], {"error": "missing"})
            (self.folder / f"{model}.predictions.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "changed predictions"):
                batch.grade(self.folder)
            self.assertEqual(grader.call_count, 2)


@unittest.skipUnless(
    anndata is not None and (ROOT / "combined" / "cellanalogy_alpha.h5ad").is_file(),
    "Requires local alpha-003 development data",
)
class MeasuredPreviewTests(unittest.TestCase):
    def test_native_round_trip_on_all_59_pairs(self):
        # Only local development inputs. No real client is created or contacted.
        with TemporaryDirectory() as tmp, patch.object(
            batch, "Client", side_effect=AssertionError("network")
        ), redirect_stdout(io.StringIO()):
            folder = Path(tmp) / "simulation"
            batch.prepare(folder)
            raw, ids, _ = batch.verify(folder)
            approve_mock_stage(folder)
            for model in batch.DEFAULT_MODELS:
                client = fake_client(model)
                batch.run(folder, "submit", client)
                if client.provider == "openai":
                    records = [
                        json.loads(line) for line in client.upload.call_args.args[0].splitlines()
                    ]
                    self.assertTrue(all(r["body"]["store"] is False for r in records))
                    bodies = [json.loads(r["body"]["input"]) for r in records]
                else:
                    records = json.loads(client.create.call_args.args[0])["requests"]
                    bodies = [json.loads(r["params"]["messages"][0]["content"]) for r in records]
                self.assertEqual(len(records), 118)
                self.assertEqual([r["custom_id"] for r in records], ids)
                self.assertEqual(
                    Counter(r["support"]["track"] for r in bodies),
                    {"species": 48, "modality": 24, "donor": 46},
                )
                self.assertTrue(
                    all(set(r) == {"support", "query"} and set(r["query"]) == {"C"} for r in bodies)
                )
                client.results.return_value = [
                    response(client.provider, model, key, 0) for key in reversed(ids)
                ]
                batch.run(folder, "collect", client)
            scores = batch.grade(folder)
            for record in scores.values():
                summary = record["summary"]
                self.assertEqual((summary["inputs"], summary["valid_inputs"]), (118, 118))
                self.assertEqual((summary["valid_pairs"], summary["solved"]), (59, 0))
                self.assertEqual(summary["weighted_pass_pct"], 0)
                self.assertTrue(summary["eligible_for_rank"])
