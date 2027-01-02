"""A2 synthetic checks. No service, credentials, measured files or SDK."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import unittest
from unittest.mock import Mock, call, patch

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from alpha.build import checksum
    from evaluation.gateway import modal_api, modal_app, modal_run, modal_stream as stream
    from evaluation.gateway import modal_validation as gate
    from evaluation.protocol import digest
    from tools import mts_anshul_health as health, mts_anshul_replay as a1
    from test_modal_stream import MODEL, MATRIX, TEXT, END, Response, chunk


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt for A2")
class StreamTests(unittest.TestCase):
    def setUp(self):
        self.conn = self.enterContext(patch.object(stream, "HTTPSConnection")).return_value
        self.enterContext(patch.object(stream.adapter, "tls_context"))
        self.body = gate.controls(MODEL)["species"]
        self.good = json.dumps({"counts": MATRIX})

    def request(self, *responses):
        self.conn.getresponse.side_effect = responses
        return stream.request("offline", "SENTINEL", self.body)

    def test_contract_and_redaction(self):
        bad = ["```" + self.good + "```", TEXT, '{"counts":null,"counts":' + TEXT + '}',
               json.dumps({"counts": MATRIX, "SENTINEL": 1}),
               json.dumps({"counts": [[0] * 65] * 8})]
        bad.extend(json.dumps({"counts": [[v] * 64] * 8}) for v in (True, 1.0, -1, 2**31))
        for payload in bad + [self.good]:
            wire = chunk(payload, "stop", reasoning_content="SENTINEL") + END
            record = self.request(Response(wire))
            expected = "valid" if payload == self.good else "invalid"
            self.assertEqual(health.diagnostic(record)["status"], expected)
            self.assertNotIn("SENTINEL", json.dumps(record))
            self.assertNotIn("prediction", json.dumps(health.diagnostic(record)))
        for wire in (chunk(self.good, "stop"), chunk(self.good) + END):
            self.assertEqual(self.request(Response(wire))["trace"], {"error": "transport_error"})

    def test_length_stop_retains_only_usage(self):
        for text in (None, "SENTINEL"):
            record = self.request(Response(chunk(text, "length") +
                b'data: {"choices":[],"usage":{"completion_tokens":249152}}\n\n' + END))
            self.assertEqual(record["trace"], {"error": "max_tokens"})
            detail = health.diagnostic(record)
            self.assertEqual(detail["status"], "truncated")
            self.assertEqual(detail["output_tokens"], 249152)
            self.assertIsNone(detail["input_tokens"])
            self.assertEqual(detail["first_content_s"] is None, text is None)
            self.assertNotIn("SENTINEL", json.dumps(record))

    def timed(self, times):
        # Advance a fake clock per complete event without sleeping or starting a timer thread.
        clock = Mock(return_value=0)

        def events(_):
            for instant, data in times:
                clock.return_value = instant
                yield data.decode().removeprefix("data: ").strip()

        with patch.object(stream.time, "monotonic", clock), patch.object(stream, "_events", events):
            attempt = stream._Attempt(0, 3600, 600)
            try:
                trace = attempt.consume(None, MODEL, wrapped=True)
            except TimeoutError:
                trace = {"error": "timeout"}
            return health.diagnostic(dict(trace=trace, timing=attempt.timing(trace), http=200))

    def test_deadlines_and_active_delayed_content(self):
        role = chunk(role="assistant")
        activity = chunk(reasoning_content="SENTINEL")
        for phase, times in [
            ("first_data", [(900, role)]),
            ("idle", [(1, role), (601, activity)]),
            ("wall", [(1, role)] + [(i, activity) for i in range(500, 3501, 500)] +
             [(3600, activity)]),
        ]:
            detail = self.timed(times)
            self.assertEqual(detail["timeout_phase"], phase)
            self.assertEqual(detail["status"], "timeout_" + phase)
            self.assertEqual(detail["elapsed_s"], times[-1][0])
        result = self.timed([(1, role), (500, activity), (933, chunk(self.good, "stop")),
                             (933.5, END)])
        self.assertEqual(result, dict(status="valid", http=200, first_data_s=1, first_content_s=933,
                                      elapsed_s=933.5, max_gap_s=499, events=3, timeout_phase=None,
                                      input_tokens=None, output_tokens=None))

    def test_only_rate_rejection_backs_off(self):
        with patch.object(stream.time, "sleep") as sleep:
            out = self.request(Response(status=429, **{"Retry-After": "10"}),
                               Response(chunk(self.good, "stop") + END))
            self.assertEqual(out["rate_retries"], 1)
            for status in (502, 503):
                record = self.request(Response(status=status))
                self.assertEqual(health.diagnostic(record)["status"], "service")
                self.assertEqual(record["timing"]["events"], 0)
            self.request(ConnectionResetError("SENTINEL"))
            sleep.assert_called_once_with(10)
            self.assertEqual(self.conn.request.call_count, 5)


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt for A2")
class HealthTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        (tmp / "trial").mkdir(mode=0o700)
        self.root = tmp / "controls"
        self.root.mkdir(mode=0o700)
        self.plan, self.revs = health.synthetic_controls(self.root)
        self.slug = gate.MODELS[0]
        self.path = self.root / "counts" / self.slug / "species.json"

    def inspect(self):
        return health.inspect_controls(self.root, self.plan, self.revs)

    def assert_dispatch_blocked(self, reason):
        # Only the source stage is mocked. Run the real pre-dispatch control check
        # with a disposable trial and its sibling controls, never a live service.
        stage = self.root.parent / "trial"
        plan = dict(self.plan, api_sha256=checksum(Path(modal_api.__file__)))
        review = dict(control_directory=self.root.name, plan_sha256=digest(plan),
                      approval_ref="fixture", spending_approved=True, data_release_approved=True)
        (stage / "approval.json").write_text(json.dumps(review))
        remote = Mock()
        with patch.object(modal_run.modal_grade, "_stage", return_value=(b"", plan)), \
                self.assertRaisesRegex(ValueError, reason):
            modal_app.collect(stage, self.slug, {}, remote)
        remote.remote.assert_not_called()

    def test_all_fifteen_and_no_warmup_substitute(self):
        self.assertTrue(gate.passed(self.inspect()))
        record = json.loads(self.path.read_text())
        self.path.with_name("warmup.json").write_text(json.dumps(record))
        self.path.with_suffix(".pending").touch()
        self.assert_dispatch_blocked("15 valid")
        self.path.with_suffix(".pending").unlink()
        self.path.write_text(json.dumps(dict(record, outcome="invalid")))
        for missing in (False, True):
            if missing:
                self.path.unlink()
            report = self.inspect()
            self.assertEqual(sum(v == "ok" for m in report.values() for v in m.values()), 14)
            self.assert_dispatch_blocked("15 valid")

    def test_changed_hash_revision_or_policy_blocks(self):
        record = self.path.read_text()
        self.path.write_text(json.dumps(dict(json.loads(record), body_sha256="changed")))
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.inspect()
        self.assert_dispatch_blocked("Changed synthetic receipt")
        self.path.write_text(record)
        # Change the actual input and leave its recorded manifest untouched.
        controls = gate.controls

        def changed(alias):
            requests = controls(alias)
            requests["species"]["messages"][1]["content"] += " changed"
            return requests

        with patch.object(gate, "controls", changed):
            self.assert_dispatch_blocked("Changed synthetic controls")
        with patch.dict(self.revs, {self.slug: "other"}), self.assertRaisesRegex(ValueError, "revision"):
            self.inspect()
        for edit in (dict(concurrency=3), dict(stream_sha256="changed"), dict(wall_seconds=3601),
                     dict(output_policy="provider_default"), dict(max_tokens=4096)):
            with patch.dict(self.plan, edit), self.assertRaises(ValueError):
                self.inspect()

    def test_invalid_first_matrix_pauses_unsent_requests(self):
        plan, service, bodies = self.streaming_stage()
        remote = Mock()
        remote.remote.side_effect = [
            {"available": True}, dict(http=200, trace={"error": "invalid"}, usage={})
        ]
        with patch.object(modal_run, "checked", return_value=(plan, bodies)), \
                patch.object(modal_run.modal_grade, "lock") as lock, redirect_stdout(StringIO()):
            with self.assertRaisesRegex(ValueError, "first streaming"):
                modal_app.collect(self.root, self.slug, service, remote)
            lock.assert_not_called()
        self.assertEqual([c.args[1] for c in remote.remote.call_args_list], [-1, 0])
        first = json.loads((self.root / self.slug / "000.json").read_text())
        result = health.summary([first] + [health.UNSENT] * 117)
        self.assertEqual(result["assigned"], 118)
        self.assertEqual(result["terminal"], 1)
        self.assertEqual(result["outcomes"], {"invalid": 1, "unsent": 117})

    def test_a1_reconciliation_and_unknowns(self):
        reader, pairs, answers = a1.examples(5)
        del answers[pairs[0].keys[0]]
        del answers[pairs[0].keys[1]]
        answers[pairs[1].keys[0]] = {"prediction": [[0] * 65] * 8}
        rows = a1.score(reader, pairs, answers)["rows"]
        keys = sorted(k for pair in pairs for k in pair.keys)
        slots = {k: dict(trace=answers[k]) if k in answers else None for k in keys}
        result = health.summary(slots, scored_rows=rows)
        self.assertEqual(result["outcomes"], {"valid": 7, "invalid": 1, "missing": 2})
        self.assertEqual(result["pairs_by_valid"], [1, 1, 3])
        self.assertEqual(result["usage"]["input_tokens"], dict(known_sum=None, unknown=10))
        self.assertEqual((result["assigned"], result["terminal"], result["valid"]), (10, 8, 7))
        self.assertIsNone(health.summary(slots)["pairs_by_valid"])
        unsent = health.summary({**slots, pairs[0].keys[0]: health.UNSENT}, scored_rows=rows)
        self.assertEqual(unsent["outcomes"], {"valid": 7, "invalid": 1, "missing": 1, "unsent": 1})
        self.assertEqual(result, health.summary(dict(reversed(slots.items())), scored_rows=rows))
        with self.assertRaisesRegex(ValueError, "A1"):
            health.summary({k: slots[k] for k in keys[:-1]}, scored_rows=rows)
        with self.assertRaisesRegex(ValueError, "A1"):
            health.summary({**slots, pairs[1].keys[0]: {"trace": {"error": "timeout"}}},
                           scored_rows=rows)
        other = health.diagnostic({"trace": {"error": "SENTINEL"}, "usage": {"private": 1}})
        self.assertEqual(other["status"], "unclassified")
        self.assertNotIn("SENTINEL", json.dumps(other))

    def test_native_timeout_and_length_stop_retain_reported_usage(self):
        report = health.summary([
            {"trace": {"error": "request_timeout"}},
            {"trace": {"error": "model_context_window_exceeded"},
             "usage": {"input_tokens": 200, "output_tokens": 0}},
        ])
        self.assertEqual(report["outcomes"], {"timeout_unknown": 1, "truncated": 1})
        self.assertEqual(report["usage"]["input_tokens"], {"known_sum": 200, "unknown": 1})
        self.assertEqual(report["usage"]["output_tokens"], {"known_sum": 0, "unknown": 1})

    def test_packet_order_is_not_pair_order(self):
        reader, pairs, answers = a1.examples(3)
        keys = sorted(answers)  # paired.serialize sorts packets by digest.
        answers[keys[0]] = {"error": "http_502"}
        answers[keys[1]] = {"error": "max_tokens"}
        rows = a1.score(reader, pairs, answers)["rows"]
        slots = {k: dict(trace=answers[k], http=502 if k == keys[0] else 200) for k in keys}
        self.assertIsNone(health.summary(list(slots.values()))["pairs_by_valid"])
        report = health.summary(slots, scored_rows=rows)
        self.assertEqual(report["pairs_by_valid"], [0, 2, 1])
        self.assertEqual(report["outcomes"], {"valid": 4, "service": 1, "truncated": 1})
        slots[keys[0]], slots[keys[1]] = slots[keys[1]], slots[keys[0]]
        with self.assertRaisesRegex(ValueError, "A1 request status"):
            health.summary(slots, scored_rows=rows)

    def test_concurrent_claim_and_restart_preserve_failure(self):
        path = self.root / "000"
        started, release = Event(), Event()
        body = {"model": "fixture"}

        def send(index, request):
            started.set()
            self.assertTrue(release.wait(5))
            return dict(http=None, trace={"error": "timeout"}, usage={})

        submit = Mock(side_effect=send)

        def claim(request):
            return modal_run.attempt(path, request, None, None, time.monotonic() + 60, submit=submit)

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(claim, body)
            try:
                self.assertTrue(started.wait(5))
                with self.assertRaises(FileExistsError):
                    pool.submit(claim, body).result(timeout=5)
            finally:
                release.set()
        self.assertEqual(claim(body), first.result())
        with self.assertRaisesRegex(ValueError, "Changed completed"):
            claim(dict(body, model="changed"))
        submit.assert_called_once()

    def streaming_stage(self):
        plan = dict(self.plan, requests=118, input_bound=22000, endpoint_prefix="test-")
        service = json.loads((self.root / f"{self.slug}.endpoint.json").read_text())
        service.update(status="live", service_url="https://fixture.modal.direct",
                       model_name=service["name"])
        bodies = [dict(model="fixture", index=i) for i in range(118)]
        return plan, service, bodies

    def test_app_resume_preserves_terminal_error_and_only_sends_unsent(self):
        plan, service, bodies = self.streaming_stage()
        directory = self.root / self.slug
        directory.mkdir(mode=0o700)
        alias = modal_run.served_model(plan, self.slug, service)
        for i, body in enumerate(bodies[:-2]):
            trace = {"error": "invalid"} if i == 1 else {"prediction": MATRIX}
            record = dict(http=200, trace=trace, usage={},
                          body_sha256=digest(dict(body, model=alias)))
            (directory / f"{i:03d}.json").write_text(json.dumps(record))
        remote = Mock()
        remote.remote.side_effect = lambda slug, i, body: (
            {"available": True} if i == -1 else dict(http=200, trace={"prediction": MATRIX}, usage={})
        )
        with patch.object(modal_run, "checked", return_value=(plan, bodies)), \
                patch.object(modal_run.modal_grade, "lock", return_value={"outcomes": {}}) as lock, \
                redirect_stdout(StringIO()):
            modal_app.collect(self.root, self.slug, service, remote)
        self.assertEqual(sorted(c.args[1] for c in remote.remote.call_args_list), [-1, 116, 117])
        traces = lock.call_args.args[2]
        self.assertEqual(len(traces), 118)
        self.assertEqual(traces[1], {"error": "invalid"})

    def test_listing_then_502_blocks_remaining_requests_even_after_restart(self):
        plan, service, bodies = self.streaming_stage()
        remote = Mock()
        remote.remote.side_effect = [{"available": True},
            dict(http=502, trace={"error": "http_502"}, timing={"events": 0}, usage={}),
            {"available": True}]
        with patch.object(modal_run, "checked", return_value=(plan, bodies)), \
                patch.object(modal_run.modal_grade, "lock") as lock, redirect_stdout(StringIO()):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "first streaming"):
                    modal_app.collect(self.root, self.slug, service, remote)
            lock.assert_not_called()
        alias = modal_run.served_model(plan, self.slug, service)
        listing = call(self.slug, -1, None)
        self.assertEqual(remote.remote.call_args_list,
                         [listing, call(self.slug, 0, dict(bodies[0], model=alias)), listing])
        saved = json.loads((self.root / self.slug / "000.json").read_text())
        self.assertEqual(health.diagnostic(saved)["status"], "service")

    def test_separated_service_errors_do_not_pause_or_retry(self):
        plan, service, bodies = self.streaming_stage()
        remote = Mock()

        def reply(slug, i, body):
            if i == -1:
                return {"available": True}
            if i in (1, 3, 5):
                return dict(http=502, trace={"error": "http_502"}, usage={})
            if i == 2:
                return dict(http=200, trace={"error": "invalid"}, usage={})
            return dict(http=200, trace={"prediction": MATRIX}, usage={})

        remote.remote.side_effect = reply
        with patch.object(modal_run, "checked", return_value=(plan, bodies)), \
                patch.object(modal_run.modal_grade, "lock", return_value={"outcomes": {}}) as lock, \
                redirect_stdout(StringIO()):
            modal_app.collect(self.root, self.slug, service, remote)
        self.assertEqual(sorted(c.args[1] for c in remote.remote.call_args_list), list(range(-1, 118)))
        traces = lock.call_args.args[2]
        self.assertEqual([t.get("error") for t in traces[1:6]],
                         ["http_502", "invalid", "http_502", None, "http_502"])

    def test_repeated_service_errors_pause_until_review_then_resume_only_unsent(self):
        plan, service, bodies = self.streaming_stage()
        stage = self.root.parent / "trial"
        directory = stage / self.slug
        approval = stage / "approval.json"
        approval.write_text("{}")
        remote = Mock()

        def reply(slug, i, body):
            if i == -1:
                return {"available": True}
            # Fail the 47th and 48th generations after a healthy start.
            if i in (46, 47):
                status = 502 if i == 46 else 503
                return dict(http=status, trace={"error": f"http_{status}"}, usage={})
            return dict(http=200, trace={"prediction": MATRIX}, usage={})

        remote.remote.side_effect = reply
        with patch.object(modal_run, "checked", return_value=(plan, bodies)), \
                patch.object(modal_run.modal_grade, "lock", return_value={"outcomes": {}}) as lock, \
                redirect_stdout(StringIO()):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "Repeated service failures") as paused:
                    modal_app.collect(stage, self.slug, service, remote)
                lock.assert_not_called()
                sent = [c.args[1] for c in remote.remote.call_args_list if c.args[1] >= 0]
                self.assertEqual(sorted(sent), list(range(48)))
                self.assertFalse(list(directory.glob("*.pending")))
            before = [json.loads((directory / f"{i:03d}.json").read_text()) for i in range(48)]
            report = health.summary(before + [health.UNSENT] * 70)
            self.assertEqual(report["outcomes"], {"valid": 46, "service": 2, "unsent": 70})
            self.assertEqual((report["terminal"], report["assigned"]), (48, 118))
            token = digest([digest(plan), self.slug, 47, before[-2:]])
            self.assertIn(token, str(paused.exception))
            approval.write_text(json.dumps({"reviewed_service_pauses": ["unrelated"]}))
            remote.reset_mock()
            with self.assertRaisesRegex(ValueError, "Repeated service failures"):
                modal_app.collect(stage, self.slug, service, remote)
            self.assertEqual(remote.remote.call_args_list, [call(self.slug, -1, None)])
            approval.write_text(json.dumps({"reviewed_service_pauses": [token]}))
            remote.reset_mock()
            modal_app.collect(stage, self.slug, service, remote)
            self.assertEqual(sorted(c.args[1] for c in remote.remote.call_args_list),
                             [-1, *range(48, 118)])
            lock.assert_called_once()
            traces = lock.call_args.args[2]
            self.assertEqual(len(traces), 118)
            self.assertEqual(traces[46:48], [{"error": "http_502"}, {"error": "http_503"}])

    def test_interrupted_submission_blocks_app_restart(self):
        directory = self.root / self.slug
        directory.mkdir(mode=0o700)
        submit = Mock(side_effect=ConnectionResetError())
        with self.assertRaises(ConnectionResetError):
            modal_run.attempt(directory / "000", {}, None, None, time.monotonic() + 30, submit=submit)
        remote = Mock()
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            modal_app.collect(self.root, self.slug, {}, remote)
        remote.remote.assert_not_called()
        self.assertTrue((directory / "000.pending").exists())
