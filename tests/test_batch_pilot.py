"""No live API access or measured data in the batch submission tests."""

import contextlib
import io
import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from evaluation.gateway import batch_pilot as batch
from evaluation.gateway.adapter import encode
from evaluation.gateway.batch_api import Client, ProviderError


class PilotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.raw = b'{}\n' * batch.N
        self.ids = [f"{i:032x}" for i in range(batch.N)]
        digest = patch.object(batch, "PACKETS", sha256(self.raw).hexdigest())
        parser = patch.object(batch, "messages", return_value=("test", "input"))
        for mock in (digest, parser):
            mock.start()
            self.addCleanup(mock.stop)
        self.plan = batch.plan(self.raw, self.ids)
        (self.folder / "requests.jsonl").write_bytes(self.raw)
        batch.write(self.folder / "ids.json", self.ids)
        batch.write(self.folder / "plan.json", self.plan)
        self.approval = dict(
            plan_sha256=sha256(encode(self.plan)).hexdigest(), data_release_approved=True,
            spending_approved=True, approval_ref="synthetic", usd_cap=55,
        )
        batch.write(self.folder / "approval.json", self.approval)

    def test_batch_bindings_and_cost(self):
        self.assertEqual(self.plan["reserved_micro"], 53_631_000)
        self.assertEqual(sum(r["calls"] for r in self.plan["models"].values()), 606)
        self.assertEqual(set(self.plan["models"]), {
            "gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra",
            "claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6",
        })
        for provider, models in batch.PRICES.items():
            for name in models:
                body = batch.payload(provider, name, self.raw, self.ids)
                if provider == "openai":
                    entries = list(map(json.loads, body.splitlines()))
                    self.assertTrue(all(r["url"] == "/v1/responses" for r in entries))
                    self.assertTrue(all(r["body"]["store"] is False for r in entries))
                    self.assertTrue(all(
                        r["body"]["prompt_cache_options"] == {"mode": "explicit"} for r in entries
                    ))
                else:
                    entries = json.loads(body)["requests"]
                self.assertEqual([r["custom_id"] for r in entries], self.ids)
                self.assertTrue(all((r.get("body") or r.get("params"))["model"] == name
                                    for r in entries))

    def test_approval_digest_and_cap(self):
        for field, value in (("data_release_approved", False), ("spending_approved", False),
                             ("usd_cap", 53.63), ("plan_sha256", "changed")):
            batch.write(self.folder / "approval.json", dict(self.approval, **{field: value}))
            with self.assertRaises(ValueError):
                batch.reviewed(self.folder)
        batch.write(self.folder / "approval.json", self.approval)
        (self.folder / "requests.jsonl").write_bytes(self.raw + b" ")
        with self.assertRaises(ValueError):
            batch.reviewed(self.folder)

    def test_replaying_submission_does_not_post_twice(self):
        with contextlib.redirect_stdout(io.StringIO()):
            for provider in batch.PRICES:
                client = Mock(provider=provider)
                client.upload.return_value = "file-synthetic"
                client.create.return_value = dict(id="batch_test", status="validating")
                batch.run(self.folder, "submit", provider, client)
                batch.run(self.folder, "submit", provider, client)
                self.assertEqual(client.create.call_count, 3)
                self.assertEqual(client.upload.call_count, 3 if provider == "openai" else 0)

    def test_historical_stage_preserves_receipts_but_cannot_submit(self):
        old = batch.plan(self.raw, self.ids, historical=True)
        self.assertEqual(old["reserved_micro"], 54_060_048)
        self.assertEqual(set(old["models"]) - set(self.plan["models"]),
                         {"gpt-6-luna", "claude-haiku-5-5"})
        batch.write(self.folder / "plan.json", old)
        batch.write(self.folder / "approval.json", dict(
            self.approval, plan_sha256=sha256(encode(old)).hexdigest()
        ))
        self.assertEqual(batch.reviewed(self.folder)[2], old)
        for model, job in old["models"].items():
            if model in batch.ACTIVE_MODELS:
                self.assertEqual(job, self.plan["models"][model])
            batch.write(self.folder / (model + ".json"), dict(
                id="batch_" + model.replace(".", "_"), body_sha256=job["body_sha256"]
            ))
        for provider, excluded in [("openai", "gpt-6-luna"), ("anthropic", "claude-haiku-5-5")]:
            client = Mock(provider=provider)
            client.status.side_effect = lambda key: dict(id=key, status="in_progress")
            with self.assertRaises(ValueError):
                batch.run(self.folder, "submit", provider, client)
            with self.assertRaises(ValueError):
                batch.submit_once(self.folder / "extra.json", client, excluded, b"", 1)
            client.create.assert_not_called()
            client.upload.assert_not_called()
            with contextlib.redirect_stdout(io.StringIO()):
                batch.run(self.folder, "collect", provider, client)
            self.assertEqual(client.status.call_count, 3)
            self.assertNotIn(excluded.replace(".", "_"), str(client.status.call_args_list))

    def test_uncertain_outcome_blocks_duplicate(self):
        client = Mock(provider="anthropic")
        client.create.side_effect = TimeoutError()
        path = self.folder / "reserved.json"
        with self.assertRaises(TimeoutError):
            batch.submit_once(path, client, "claude-opus-5-6", b"payload", 1)
        self.assertEqual(json.loads(path.read_text())["status"], "submitting")
        with self.assertRaises(FileExistsError):
            batch.submit_once(path, client, "claude-opus-5-6", b"payload", 1)
        client.create.assert_called_once()

    def test_error_does_not_include_response_text(self):
        self.assertNotIn("secret", str(ProviderError(400, {"error": {"message": "secret"}})))
        client = Client("openai", "synthetic")
        with patch.object(client, "_call") as api:
            with self.assertRaises(ValueError):
                client.status("../unrelated")
            api.assert_not_called()
