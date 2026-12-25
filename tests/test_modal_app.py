"""The private App can submit only exact unattempted assignments."""

from contextlib import redirect_stdout
from io import StringIO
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
    from evaluation.gateway import modal_app as app, modal_pilot, modal_run as run, modal_worker as worker
    from evaluation.protocol import digest


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class AppTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.directory = self.root / "a"
        self.directory.mkdir(mode=0o700)
        self.plan = dict(environment="test", endpoint_prefix="ca-", input_bound=22000,
                         models={"a": dict(repo="example/model", mode="dedicated")})
        self.info = dict(endpoint_id="ep-original", name="ca-a", environment_name="test",
                         serving_mode="dedicated", model_name="ca-a", repo_id="example/model",
                         requires_proxy_auth=True, status="live", service_url="https://a.modal.direct")
        self.bodies = [dict(model="example/model", messages=[str(i)]) for i in range(3)]
        self.local = [dict(b, model="ca-a") for b in self.bodies]
        self.enterContext(patch.object(app.modal_grade, "_stage", return_value=(None, self.plan)))
        self.enterContext(patch.object(run, "checked", return_value=(self.plan, self.bodies)))
        self.enterContext(redirect_stdout(StringIO()))
        self.network = self.enterContext(patch.object(worker, "HTTPSConnection"))

    def manifest(self):
        return app.manifest(self.root, {"a": self.info})[1]

    def save_timeout(self):
        row = dict(body_sha256=digest(self.local[0]), http=None, trace={"error": "timeout"}, usage={})
        (self.directory / "000.json").write_text(json.dumps(row))

    def test_default_launcher_groups_models_and_requires_explicit_live(self):
        for mode in ("--probe", "--live"):
            args = ["pilot", "run", str(self.root), "a", "b", mode]
            with patch("sys.argv", args), patch.object(app, "launch") as launch:
                modal_pilot.main()
                launch.assert_called_once_with(self.root, ["a", "b"], live=(mode == "--live"))
        with patch("sys.argv", args[:-1]), patch("sys.stderr", StringIO()), \
                patch.object(app, "launch") as launch, self.assertRaises(SystemExit):
            modal_pilot.main()
        launch.assert_not_called()

    def test_manifest_excludes_pending_and_completed_and_binds_alias(self):
        self.save_timeout()
        (self.directory / "001.pending").touch()
        item = self.manifest()["a"]
        self.assertEqual(item, dict(host="a.modal.direct", alias="ca-a",
                                    assignments={"2": digest(self.local[2])}))
        self.info["endpoint_id"] = "replacement"
        with self.assertRaisesRegex(ValueError, "Changed deployment"):
            self.manifest()
        remote = Mock()
        with self.assertRaisesRegex(ValueError, "reservations"):
            app.collect(self.root, "a", self.info, remote)
        remote.remote.assert_not_called()

    def test_probe_and_replay_protection(self):
        targets = self.manifest()
        claims = Mock()
        claims.put.side_effect = [True, False]
        with patch.object(worker, "exchange", return_value=(200, {"data": [{"id": "ca-a"}]}, 0)) as get:
            self.assertEqual(worker.invoke(targets, "a", -1, None, claims, "fixture"),
                             {"available": True})
            get.assert_called_once_with("a.modal.direct", "fixture")
        for index, body in [(0, self.local[1]), (0, self.bodies[0]), (9, self.local[0])]:
            with self.assertRaises(ValueError):
                worker.invoke(targets, "a", index, body, claims, "fixture")
        claims.put.assert_not_called()
        args = (targets, "a", 0, self.local[0], claims, "fixture")
        with patch.object(worker, "exchange", side_effect=TimeoutError()) as send:
            self.assertEqual(worker.invoke(*args)["trace"], dict(error="timeout"))
            with self.assertRaisesRegex(RuntimeError, "already claimed"):
                worker.invoke(*args)
            send.assert_called_once_with("a.modal.direct", "fixture", self.local[0])
        claims.put.assert_called_with("a/0", True, skip_if_exists=True)
        self.network.assert_not_called()

    def test_only_unsent_indices_move_and_original_failure_counts(self):
        self.save_timeout()
        remote = Mock()
        attempted = []

        def submit(slug, index, body):
            if index == -1:
                return {"available": True}
            self.assertEqual(slug, "a")
            self.assertEqual(body, self.local[index])
            self.assertTrue((self.directory / f"{index:03d}.pending").exists())
            attempted.append(index)
            return dict(http=200, trace={"error": "invalid"}, usage={}, rate_retries=0)

        remote.remote.side_effect = submit
        with patch.object(app.modal_grade, "lock", return_value={"outcomes": {}}) as lock:
            app.collect(self.root, "a", self.info, remote)
        self.assertCountEqual(attempted, [1, 2])
        lock.assert_called_once_with(self.root, "a", [
            {"error": "timeout"}, {"error": "invalid"}, {"error": "invalid"}
        ])
        self.assertFalse(list(self.directory.glob("*.pending")))
        self.network.assert_not_called()

    def test_lost_app_response_blocks_resubmission(self):
        remote = Mock()
        remote.remote.side_effect = [{"available": True}, ConnectionError()]
        with self.assertRaises(ConnectionError):
            app.collect(self.root, "a", self.info, remote)
        self.assertTrue((self.directory / "000.pending").exists())
        with self.assertRaisesRegex(ValueError, "reservations"):
            app.collect(self.root, "a", self.info, remote)
        self.assertEqual(remote.remote.call_count, 2)
        self.network.assert_not_called()

    def test_competing_completion_between_check_and_claim(self):
        def publish(pending, record, **kwargs):
            self.save_timeout()
            pending.touch()
        remote = Mock()
        with patch.object(run, "write", side_effect=publish):
            saved = run.attempt(self.directory / "000", self.local[0], None, None, 0, submit=remote)
        self.assertEqual(saved["trace"], {"error": "timeout"})
        self.assertFalse((self.directory / "000.pending").exists())
        remote.assert_not_called()
