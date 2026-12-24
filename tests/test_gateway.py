"""Offline tests. All provider responses, approval references, model ids, prices and keys are fixtures."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from evaluation.gateway import adapter
from evaluation.gateway.__main__ import check_packets, ledger, scenarios, sizes

COUNTS = dict(pilot=101, balanced=738, human=8764, full=24190, human_pilot=29)
SECRET = "fixture-key-never-record"
CREDENTIALS = {name: SECRET for name in adapter.KEYS.values()}
PREDICTION = [[4] * 64 for _ in range(8)]


def support():
    panel = dict(modality="rna", width=64)
    return dict(
        track="species",
        anchor_block_sizes=[11, 11, 10],
        giver=panel,
        receiver=panel,
        output_shape=[8, 64],
        paired_anchors=False,
        A=[[i] * 64 for i in range(32)],
        B=[[i + 1] * 64 for i in range(32)],
    )


def packet(**extras):
    body = dict(support=dict(support(), **extras), query=dict(C=[[2] * 64 for _ in range(16)]))
    return dict(
        messages=[
            dict(role="system", content="fixture system prompt"),
            dict(role="user", content=json.dumps(body)),
        ]
    )


def response(provider, result=PREDICTION):
    text = json.dumps(result)
    meter = dict(input_tokens=100, output_tokens=20)
    if provider == "openai":
        part = dict(type="output_text", text=text)
        return dict(
            model="fixture-1",
            status="completed",
            usage=meter,
            output=[dict(type="reasoning"), dict(type="message", content=[part])],
        )
    if provider == "anthropic":
        meter.update(input_tokens=90, cache_read_input_tokens=10)
        return dict(
            model="fixture-1",
            stop_reason="end_turn",
            usage=meter,
            content=[dict(type="thinking"), dict(type="text", text=text)],
        )
    parts = [dict(thought=True, text="hidden reasoning"), dict(text=text)]
    return dict(
        modelVersion="fixture-1",
        candidates=[dict(finishReason="STOP", content=dict(parts=parts))],
        usageMetadata=dict(
            promptTokenCount=100, candidatesTokenCount=18, totalTokenCount=120, thoughtsTokenCount=2
        ),
    )


class GatewayTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "approval.json"
        self.db = self.path.with_name("ledger.sqlite3")
        self.config = json.loads(Path(adapter.__file__).with_name("example.json").read_text())
        self.config.update(
            data_release_approved=True, spending_approved=True, approval_ref="mock-approval", usd_cap=1
        )
        for spec in self.config["models"].values():
            spec.update(model="fixture-1", input_bound=100000, input_rate=1.25, output_rate=5)
        self.transport = Mock(return_value=response("openai"))

    def invoke(self, provider="openai", phase="predict", payload=None, live=True, **changes):
        self.path.write_bytes(adapter.encode(dict(self.config, **changes)))
        return adapter.invoke(
            self.path,
            provider,
            phase,
            payload or packet(),
            live=live,
            credentials=CREDENTIALS,
            transport=self.transport,
        )

    def test_cost_free_sizing_uses_whole_template_rotations(self):
        task = dict(
            giver="animal",
            receiver="person",
            track="species",
            modalities=["rna", "rna"],
            anchors=["a", "b", "c"],
            target="d",
        )
        rows = [dict(task, target=target) for target in ("d", "e") for _ in range(3)]
        data = self.path.with_name("episodes.jsonl")
        data.write_bytes(b"".join(adapter.encode(t) + b"\n" for t in rows))
        manifest = dict(
            version="fixture",
            sources=dict(person=dict(species="Human")),
            files={data.name: sha256(data.read_bytes()).hexdigest()},
        )
        self.path.with_name("manifest.json").write_bytes(adapter.encode(manifest))
        counts = sizes(self.path.parent)
        self.assertEqual(
            counts,
            dict(
                release="fixture",
                directions=1,
                human_directions=1,
                pilot=3,
                human_pilot=3,
                human=6,
                balanced=6,
                full=6,
            ),
        )
        self.assertEqual(scenarios(counts)["pilot"], dict(calls_per_family=3, calls=9))
        self.assertFalse(self.db.exists())
        data.write_text("")
        with self.assertRaises(ValueError):
            sizes(self.path.parent)

    def test_local_packet_preflight_returns_only_aggregates(self):
        try:
            import anndata
        except ImportError:
            self.skipTest("Install alpha/requirements.txt for packet checks")
        episode = Mock()
        episode.support.side_effect = support
        episode.query.return_value = dict(C=[[2] * 64 for _ in range(16)])
        self.config.update(data_release_approved=False, spending_approved=False)
        with (
            patch("alpha.export.Reader"),
            patch("evaluation.runner.snapshot"),
            patch("evaluation.gateway.__main__.assignments", return_value=[Mock()]),
            patch("evaluation.protocol.Episode", return_value=episode),
            patch("evaluation.rehearsal.v2.schedule", return_value=[[episode]]),
            patch("evaluation.gateway.adapter.HTTPSConnection") as network,
        ):
            stats = check_packets(self.path.parent, dict(pilot=1, human_pilot=1), self.config)
            self.assertEqual(stats["predict"]["checked"], 1)
            self.assertEqual(stats["decide"]["checked"], 15)
            self.assertTrue(all(set(row) == {"checked", "max_packet_bytes"} for row in stats.values()))
            self.config["models"]["openai"]["input_bound"] = 1
            with self.assertRaises(ValueError):
                check_packets(self.path.parent, dict(pilot=1, human_pilot=1), self.config)
            network.assert_not_called()
            episode.reference.assert_not_called()
            self.assertFalse(self.db.exists())

    def test_macos_tls_fallback_preserves_configured_trust(self):
        with (
            patch.object(adapter.sys, "platform", "darwin"),
            patch.dict(adapter.os.environ, {}, clear=True),
            patch.object(adapter.ssl, "get_default_verify_paths") as paths,
            patch.object(Path, "is_file", return_value=True),
            patch.object(adapter.ssl, "create_default_context") as context,
        ):
            paths.return_value = Mock(cafile=None, capath=None)
            adapter.tls_context()
            context.assert_called_once_with(cafile="/etc/ssl/cert.pem")
            paths.return_value = Mock(cafile="/custom-ca.pem", capath=None)
            adapter.tls_context()
            context.assert_called_with()
            paths.return_value = Mock(cafile=None, capath=None)
            for variable in ("SSL_CERT_DIR", "SSL_CERT_FILE"):
                with patch.dict(adapter.os.environ, {variable: "/custom"}):
                    adapter.tls_context()
                    context.assert_called_with()

    def test_three_provider_contracts_usage_and_quotes(self):
        for family, host in [
            ("openai", "api.openai.com"),
            ("anthropic", "api.anthropic.com"),
            ("google", "generativelanguage.googleapis.com"),
        ]:
            self.transport.return_value = response(family)
            self.assertEqual(json.loads(self.invoke(family)), PREDICTION)
            server, path, headers, body = self.transport.call_args.args
            self.assertEqual(server, host)
            self.assertIn(SECRET, str(headers))
            self.assertNotIn(SECRET, str(body) + path)
            self.assertNotIn("tools", body)
            self.assertIn("fixture system prompt", str(body))
            if family == "openai":
                self.assertFalse(body["store"])
            elif family == "anthropic":
                self.assertEqual(headers["anthropic-version"], "2026-10-21")
            else:
                self.assertEqual(path, "/v1beta/models/fixture-1:generateContent")
        log = ledger(self.db, self.config)
        self.assertEqual(len(log), 3)
        for row in log:
            self.assertEqual(row["version"], "fixture-1")
            self.assertEqual(row["charged_or_reserved_micro_usd"], 225)
            self.assertEqual(row["output_tokens"], 20)
        for forbidden in (SECRET, "fixture system prompt", "hidden reasoning"):
            self.assertNotIn(forbidden.encode(), self.db.read_bytes())
        rows = scenarios(COUNTS, self.config, log)
        self.assertEqual(rows["pilot"]["calls"], 303)
        self.assertFalse(rows["pilot"]["within_fresh_cap"])
        self.assertEqual(rows["pilot"]["projected_usd_from_logged_attempts"], 0.068175)
        self.assertEqual(rows["human_rehearsal_one_seed"]["calls"], 1305)
        self.assertEqual(rows["balanced"]["calls"], 2214)
        self.assertEqual(rows["human"]["calls"], 26292)
        self.assertEqual(rows["full"]["calls"], 72570)

    def test_no_transport_before_every_gate(self):
        for changes in (
            dict(live=False),
            dict(approval_ref=""),
            dict(data_release_approved="true"),
            dict(spending_approved=False),
            dict(usd_cap=0),
            dict(usd_cap=0.01),
            dict(usd_cap=float("inf")),
            dict(stage="scale"),
            dict(stage="rehearsal_pilot"),
            dict(calls_per_family=dict(predict=102, decide=0)),
            dict(phase="decide"),
            dict(payload=packet(D=[[42]])),
            dict(payload=packet(donor="private")),
        ):
            with self.subTest(changes=list(changes)), self.assertRaises(ValueError):
                self.invoke(**changes)
        self.config["models"]["google"]["model"] = "not/allowed"
        with self.assertRaises(ValueError):
            self.invoke()
        self.transport.assert_not_called()

    def test_gate_before_credentials_from_isolated_runner(self):
        self.path.write_bytes(adapter.encode(dict(self.config, data_release_approved=False)))
        cmd = [
            sys.executable,
            "-I",
            str(Path(adapter.__file__).resolve()),
            "--config",
            str(self.path),
            "--phase",
            "predict",
            "--provider",
            "openai",
            "--live",
        ]
        p = subprocess.run(
            cmd, input=adapter.encode(packet()), env={}, cwd=self.path.parent, capture_output=True
        )
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, b"")
        self.assertNotIn(b"fixture system prompt", p.stderr)
        self.assertFalse(self.db.exists())

    def test_known_usage_is_charged_on_invalid_output_and_call_cap_is_strict(self):
        self.config["calls_per_family"]["predict"] = 1
        self.transport.return_value = response("openai", [[-1]])
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.invoke()
        self.transport.assert_called_once()
        (row,) = ledger(self.db, self.config)
        self.assertEqual(row["status"], "invalid")
        self.assertEqual(row["charged_or_reserved_micro_usd"], 225)

    def test_shared_cap_and_config_binding(self):
        limit = adapter.ceiling(self.config, "openai", "predict")
        self.config["usd_cap"] = limit / adapter.MICRO
        self.invoke()
        with self.assertRaises(ValueError):
            self.invoke("google")
        with self.assertRaises(ValueError):
            self.invoke("anthropic", usd_cap=100)
        self.transport.assert_called_once()

    def test_reservation_survives_unknown_outcome_without_retry(self):
        def timeout(*args):
            with self.assertRaises(ValueError):
                self.invoke("anthropic")
            raise TimeoutError("simulated timeout")

        self.transport.side_effect = timeout
        with self.assertRaises(TimeoutError):
            self.invoke()
        with self.assertRaises(ValueError):
            self.invoke("google")
        (row,) = ledger(self.db, self.config)
        self.assertEqual(row["status"], "unknown")
        self.assertEqual(
            row["charged_or_reserved_micro_usd"], adapter.ceiling(self.config, "openai", "predict")
        )
        self.transport.assert_called_once()

    def test_overrun_halts_other_providers(self):
        self.transport.return_value["usage"]["input_tokens"] = 100001
        for family in ("openai", "google"):
            with self.assertRaises(ValueError):
                self.invoke(family)
        self.transport.assert_called_once()
        self.assertEqual(ledger(self.db, self.config)[0]["status"], "overrun")

    def test_matched_rehearsal_three_arms_before_query(self):
        try:
            from evaluation.rehearsal.practice import play, decide
        except ImportError:
            self.skipTest("Install alpha/requirements.txt for rehearsal")
        self.config.update(stage="rehearsal_pilot", calls_per_family=dict(predict=0, decide=15))

        def policy(view):
            self.transport.return_value = response("google", decide(view))
            with self.assertRaises(ValueError):
                self.invoke("google", "decide", dict(view, C=[[1]]))
            reply = self.invoke("google", "decide", view)
            sent = json.loads(self.transport.call_args.args[-1]["contents"][0]["parts"][0]["text"])
            self.assertEqual(sent, view)
            return json.loads(reply)

        records = play(support(), 123, policy)
        self.assertEqual(set(records), {"blind", "distribution", "specificity"})
        self.assertEqual(self.transport.call_count, 15)
        self.assertEqual(ledger(self.db, self.config)[0]["calls"], 15)


if __name__ == "__main__":
    unittest.main()
