"""No-network checks for the Modal transport, using synthetic stages and responses."""

from contextlib import redirect_stdout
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
    from evaluation.gateway import modal_run as runner
    from evaluation.protocol import digest


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class ModalRunTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.job = dict(repo="example/test", mode="shared")
        self.plan = dict(
            environment="test-env", endpoint_prefix="fixture-", models={"a": self.job},
            requests=118, max_tokens=4096, trials=1, input_bound=22000,
        )
        self.host = "fixture-a.us-west.modal.direct"
        self.info = dict(
            name="fixture-a", environment_name="test-env", repo_id=self.job["repo"],
            status="live", requires_proxy_auth=True, serving_mode="shared",
            service_url="https://" + self.host,
        )
        self.body = dict(model=self.job["repo"], messages=[], stream=False, max_tokens=4096)
        self.connection = self.enterContext(patch.object(runner.modal_worker, "HTTPSConnection"))
        self.enterContext(patch.object(runner.modal_worker.adapter, "tls_context"))
        self.sleep = self.enterContext(patch.object(runner.time, "sleep"))

    def attempt(self, name="000", body=None):
        return runner.attempt(
            self.folder / name, body or self.body, self.host, "fixture-auth",
            runner.time.monotonic() + 30,
        )

    def test_service_must_match_approved_deployment(self):
        self.assertEqual(runner.service_host(self.plan, "a", self.info), self.host)
        urls = (
            "http://" + self.host, "https://modal.direct", "https://a.modal.direct.example.org",
            "https://user@" + self.host, "https://" + self.host + ":443",
            "https://" + self.host + "/v1", "https://" + self.host + "?q=1",
            "https://" + self.host + "#fragment",
        )
        for edit in [
            *[dict(service_url=url) for url in urls], dict(name="fixture-b"),
            dict(environment_name="other"), dict(requires_proxy_auth=False),
            dict(serving_mode="dedicated"), dict(repo_id="another/model"), dict(status="stopped"),
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                runner.service_host(self.plan, "a", dict(self.info, **edit))
        self.connection.assert_not_called()

    def test_shared_repo_and_dedicated_alias(self):
        self.assertEqual(runner.served_model(self.plan, "a", self.info), self.job["repo"])
        self.job["mode"] = "dedicated"
        self.info.update(serving_mode="dedicated", model_name="fixture-a")
        self.assertEqual(runner.served_model(self.plan, "a", self.info), "fixture-a")
        with self.assertRaisesRegex(ValueError, "alias"):
            runner.served_model(self.plan, "a", dict(self.info, model_name="other"))
        records = [
            dict(http=200, usage=dict(input_tokens=10), trace=dict(error="invalid")),
            dict(http=200, usage=dict(input_tokens=10), trace=dict(error="refusal")),
        ]
        with patch.object(runner, "checked", return_value=(self.plan, [self.body] * 2)), \
                patch.object(runner, "attempt", side_effect=records) as attempt, \
                patch.object(runner.modal_grade, "lock", return_value=dict(outcomes={})) as lock, \
                redirect_stdout(StringIO()):
            runner.run(self.folder, "a", self.info, "fixture-auth", concurrency=1)
        self.assertEqual([c.args[1]["model"] for c in attempt.call_args_list], ["fixture-a"] * 2)
        lock.assert_called_once_with(self.folder, "a", [r["trace"] for r in records])
        self.connection.assert_not_called()

    def test_redirect_is_not_followed_or_replayed(self):
        conn = self.connection.return_value
        response = conn.getresponse.return_value
        response.status = 307
        response.getheader.return_value = "0"
        result = self.attempt()
        self.assertEqual(result["trace"], {"error": "http_307"})
        self.assertEqual(self.attempt(), result)
        self.connection.assert_called_once()
        conn.request.assert_called_once()
        self.assertEqual(conn.request.call_args.args[:2], ("POST", "/v1/chat/completions"))
        response.read.assert_not_called()
        conn.close.assert_called_once()
        self.assertNotIn("fixture-auth", (self.folder / "000.json").read_text())

    def test_429_honors_retry_after_and_replays_only_completed_record(self):
        reply = dict(
            model=self.job["repo"], usage=dict(prompt_tokens=220, completion_tokens=140),
            choices=[dict(finish_reason="stop", message=dict(content=json.dumps([[1]*64]*8)))],
        )
        with patch.object(runner, "exchange", side_effect=[(429, None, 12), (200, reply, 0)]) as send:
            result = self.attempt()
            self.assertEqual(self.attempt(), result)
            with self.assertRaisesRegex(ValueError, "Changed completed"):
                self.attempt(body=dict(self.body, model="other"))
        self.sleep.assert_called_once_with(12)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(result["rate_retries"], 1)
        self.assertEqual(result["trace"], dict(prediction=[[1] * 64] * 8))
        self.assertFalse((self.folder / "000.pending").exists())

    def test_ambiguous_failures_never_reissue(self):
        for i, (failure, expected) in enumerate([
            (TimeoutError(), "timeout"), (ConnectionResetError(), "transport_error"),
            (ValueError("bad JSON"), "transport_error"), ((503, None, 2), "http_503"),
        ]):
            with self.subTest(expected=expected), patch.object(
                runner, "exchange", side_effect=[failure]
            ) as send:
                result = self.attempt(str(i))
                self.assertEqual(result["trace"], {"error": expected})
                self.assertEqual(result, self.attempt(str(i)))
                send.assert_called_once()
        self.sleep.assert_not_called()
        (self.folder / "000.pending").touch()
        with self.assertRaises(FileExistsError):
            self.attempt()
        self.connection.assert_not_called()

    def test_rejected_or_expired_before_generation(self):
        with patch.object(runner, "exchange", return_value=(403, None, 0)) as send:
            with self.assertRaisesRegex(ValueError, "403"):
                self.attempt()
            with self.assertRaises(TimeoutError):
                runner.attempt(self.folder / "000", self.body, self.host, "fixture-auth", 0)
            send.assert_called_once()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_approval_must_match_both_permissions_and_exact_plan(self):
        review = dict(plan_sha256=digest(self.plan), approval_ref="test",
                      data_release_approved=True, spending_approved=True)
        with patch.object(runner.modal_grade, "_stage", return_value=(b"", self.plan)):
            for edit in (dict(spending_approved=False), dict(data_release_approved=False),
                         dict(plan_sha256="changed"), dict(approval_ref="")):
                (self.folder / "approval.json").write_text(json.dumps(dict(review, **edit)))
                with self.assertRaisesRegex(ValueError, "approval"):
                    runner.run(self.folder, "a", self.info, "fixture-auth")
        self.connection.assert_not_called()

    def test_stream_stops_after_invalid_first_assignment_even_on_resume(self):
        self.plan.update(output_policy=runner.modal_format.STREAM_POLICY, concurrency=2,
                         wall_seconds=3600)
        for error in ("invalid", "not_sse", "timeout", "transport_error"):
            first = dict(http=200, trace=dict(error=error), usage={})
            with self.subTest(error=error), \
                    patch.object(runner, "checked", return_value=(self.plan, [self.body] * 2)), \
                    patch.object(runner, "service_host", return_value=self.host), \
                    patch.object(runner, "attempt", return_value=first) as attempt, \
                    redirect_stdout(StringIO()):
                (self.folder / "a").mkdir(mode=0o700, exist_ok=True)
                (self.folder / "a" / "000.json").touch()
                with self.assertRaisesRegex(ValueError, "first streaming"):
                    runner.run(self.folder, "a", self.info, None, concurrency=2, submit=object())
                attempt.assert_called_once()
