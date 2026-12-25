"""Offline checks for the synthetic-to-measured transition. No service calls."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from alpha.build import checksum
    from evaluation.gateway import modal_format, modal_stream, modal_validation as gate
    from evaluation.protocol import digest


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt")
class GateTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        panel = Path(gate.__file__).with_name("modal_panel.json")
        self.plan = dict(models=json.loads(panel.read_text()), environment="test", wall_seconds=3600,
                         output_policy=modal_format.STREAM_POLICY, concurrency=2,
                         stream_sha256=checksum(Path(modal_stream.__file__)))
        for s in gate.MODELS:
            where = self.root / "counts" / s
            where.mkdir(mode=0o700, parents=True)
            job = self.plan["models"][s]
            alias = "test-" + s if job["mode"] == "dedicated" else job["repo"]
            ep = dict(revision="fixture", endpoint_id=s, name="test-" + s, serving_mode=job["mode"],
                      environment_name="test", requires_proxy_auth=True, repo_id=job["repo"])
            (self.root / f"{s}.endpoint.json").write_text(json.dumps(ep))
            controls = gate.controls(alias)
            hashes = {str(i): digest(b) for i, b in enumerate(controls.values())}
            manifest = dict(policy=modal_format.STREAM_POLICY, id=s, revision="fixture", concurrency=2,
                            stream_hash=self.plan["stream_sha256"], assignments=hashes)
            (where / "manifest.json").write_text(json.dumps(manifest))
            for i, track in enumerate(controls):
                record = dict(model=s, track=track, body_sha256=hashes[str(i)], http=200, outcome="ok",
                              timing=dict(events=10, elapsed_s=7, first_data_s=1, first_content_s=4))
                (where / f"{track}.json").write_text(json.dumps(record))
        self.record = self.root / "counts" / gate.MODELS[0] / "donor.json"

    def ready(self):
        return gate.passed(gate.inspect(self.root, self.plan))

    def test_requires_all_three_controls_per_model(self):
        self.assertTrue(self.ready())
        self.record.with_suffix(".pending").touch()
        self.assertFalse(self.ready())
        self.record.with_suffix(".pending").unlink()
        record = json.loads(self.record.read_text())
        self.record.write_text(json.dumps(dict(record, outcome="timeout")))
        self.assertFalse(self.ready())
        self.record.unlink()
        self.assertFalse(self.ready())
        self.assertFalse(gate.passed({}))

    def test_invalid_receipts_fail_closed(self):
        record = json.loads(self.record.read_text())
        for changes in [dict(body_sha256="changed"), dict(http=503), dict(model="foreign"),
                        dict(timing=dict(record["timing"], elapsed_s=3700))]:
            self.record.write_text(json.dumps(dict(record, **changes)))
            with self.assertRaises(ValueError):
                self.ready()
        self.record.write_text(json.dumps(record))
        self.plan["concurrency"] = 24
        with self.assertRaises(ValueError):
            self.ready()

    def test_trial_requires_checked_receipts_and_matching_revision(self):
        stage = self.root.parent / "stream-stage"
        slug = gate.MODELS[0]
        review = {"control_directory": self.root.name}
        gate.check_trial(stage, self.plan, review, slug, {"revision": "fixture"})
        with self.assertRaisesRegex(ValueError, "revision"):
            gate.check_trial(stage, self.plan, review, slug, {"revision": "changed"})
        for bad in [None, "", "..", "./controls", str(self.root)]:
            with self.assertRaisesRegex(ValueError, "sibling"):
                gate.check_trial(stage, self.plan, {"control_directory": bad}, slug)
        self.record.unlink()
        with self.assertRaisesRegex(ValueError, "15 valid"):
            gate.check_trial(stage, self.plan, review, "another-model")
