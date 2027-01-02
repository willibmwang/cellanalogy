"""A2 offline inference audit. Only invented controls are accepted by the demo.

Run python -m tools.mts_anshul_health --synthetic from the repository root.
No SDK, submission, record repair, retry or approval path lives here.
"""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from alpha.build import checksum
from alpha.verify import require
from evaluation.gateway import modal_format, modal_run, modal_stream, modal_validation as gate
from evaluation.metrics import validate
from evaluation.protocol import digest
from tools import mts_anshul_replay as a1

# Absence of a receipt alone is never evidence that a request was not dispatched.
UNSENT = object()


def diagnostic(record):
    """Allow-list structural fields. A terminal error takes precedence over any partial answer."""
    if record is UNSENT:
        return {"status": "unsent"}
    if record is None:
        return {"status": "missing"}
    trace = record.get("trace", {})
    timing = record.get("timing") or {}
    usage = record.get("usage") or {}

    def number(value, *, integer=False):
        if type(value) is int or (not integer and type(value) is float and math.isfinite(value)):
            if value >= 0:
                return value
        return None

    http = number(record.get("http"), integer=True)
    phase = timing.get("timeout_phase")
    phase = phase if phase in ("first_data", "idle", "wall") else None
    error = trace.get("error")
    if error == "missing":
        status = "missing"
    elif error in ("timeout", "request_timeout"):
        status = "timeout_" + (phase or "unknown")
    elif http == 429:
        status = "rate_rejected"
    elif http is not None and 500 <= http < 600:
        status = "service"
    elif error in ("max_tokens", "truncated", "model_context_window_exceeded"):
        status = "truncated"
    elif error in ("invalid", "oversized", "refusal", "model_mismatch", "transport_error"):
        status = error
    elif set(trace) == {"prediction"} and http in (None, 200):
        try:
            validate(trace["prediction"], 64)
            status = "valid"
        except ValueError:
            status = "invalid"
    else:
        status = "unclassified"
    return dict(status=status, http=http, timeout_phase=phase,
                events=number(timing.get("events"), integer=True),
                **{k: number(timing.get(k)) for k in
                   ("first_data_s", "first_content_s", "max_gap_s", "elapsed_s")},
                **{k: number(usage.get(k), integer=True) for k in ("input_tokens", "output_tokens")})


def summary(records, *, scored_rows=None):
    """One model, policy and trial. Use None for missing, UNSENT only for confirmed unsent.

    For A1 supply a dict keyed by the frozen packet digest (request_sha256).
    Without the grader's pair mapping only request-level counts are available.
    """
    if scored_rows is not None:
        targets = [t for pair in scored_rows for t in pair["targets"]]
        keys = [t["request_sha256"] for t in targets]
        require(isinstance(records, dict) and len(keys) == len(records) and set(keys) == set(records),
                "A1 request roster mismatch")
        records = [records[k] for k in keys]
    elif isinstance(records, dict):
        records = records.values()
    rows = [diagnostic(record) for record in records]
    require(rows and len(rows) % 2 == 0, "Expected both slots for every pair")
    counts = Counter(row["status"] for row in rows)
    by_valid = None
    if scored_rows is not None:
        by_valid = [0, 0, 0]
        for i in range(0, len(rows), 2):
            by_valid[sum(r["status"] == "valid" for r in rows[i:i + 2])] += 1
        # A1 counts confirmed unsent slots as missing answers when scoring a frozen roster.
        buckets, errors = a1.waterfall(scored_rows)
        require(len(scored_rows) == sum(by_valid), "A1 pair count mismatch")
        require(by_valid[:2] == [buckets["neither"], buckets["one"]]
                and errors["missing"] == counts["missing"] + counts["unsent"]
                and errors["invalid"] == counts["invalid"], "A1 request counts disagree")
        for target, row, record in zip(targets, rows, records, strict=True):
            if row["status"] in ("missing", "unsent"):
                expected = "missing"
            elif row["status"] == "valid":
                expected = "ok"
            else:
                expected = record.get("trace", {}).get("error", "invalid")
            require(target["valid"] == (row["status"] == "valid") and target["status"] == expected,
                    "A1 request status mismatch")
    usage = {}
    for key in ("input_tokens", "output_tokens"):
        known = [r[key] for r in rows if r.get(key) is not None]
        usage[key] = dict(known_sum=sum(known) if known else None, unknown=len(rows) - len(known))
    return dict(assigned=len(rows), terminal=len(rows) - counts["missing"] - counts["unsent"],
                valid=counts["valid"],
                outcomes=dict(counts), pairs_by_valid=by_valid, usage=usage, diagnostics=rows)


def inspect_controls(root, plan, revisions):
    """Rebuild the 15 control requests with the production verifier. No warmups count."""
    require(plan["output_policy"] == modal_format.STREAM_POLICY, "Separate streaming plan required")
    modal_run.check_stream_policy(plan)
    report = gate.inspect(root, plan)
    if gate.passed(report):
        for slug in gate.MODELS:
            service = json.loads((root / f"{slug}.endpoint.json").read_bytes())
            require(slug in revisions and service["revision"] == revisions[slug],
                    "Missing service or changed revision")
    return report


def synthetic_controls(root, *, failed=False):
    """Build disposable receipts for the same three public synthetic inputs per model."""
    panel = json.loads(Path(gate.__file__).with_name("modal_panel.json").read_text())
    plan = dict(models=panel, environment="synthetic", output_policy=modal_format.STREAM_POLICY,
                concurrency=2, max_tokens=None, first_data_seconds=900, idle_seconds=600,
                wall_seconds=3600, stream_sha256=checksum(Path(modal_stream.__file__)))
    revisions = {}
    for slug in gate.MODELS:
        where = root / "counts" / slug
        where.mkdir(mode=0o700, parents=True)
        job = panel[slug]
        revisions[slug] = "fixture" if job["mode"] == "dedicated" else None
        service = dict(name="test-" + slug, endpoint_id=slug, revision=revisions[slug],
                       serving_mode=job["mode"], repo_id=job["repo"],
                       requires_proxy_auth=True, environment_name=plan["environment"])
        (root / f"{slug}.endpoint.json").write_text(json.dumps(service))
        alias = service["name"] if job["mode"] == "dedicated" else job["repo"]
        hashes = {}
        for i, (track, body) in enumerate(gate.controls(alias).items()):
            hashes[str(i)] = digest(body)
            receipt = dict(model=slug, track=track, body_sha256=hashes[str(i)], outcome="ok",
                           http=200, timing=dict(events=2, first_data_s=1, first_content_s=4,
                                                 max_gap_s=3, elapsed_s=5))
            if failed and slug == "nemotron-ultra" and track == "species":
                receipt.update(outcome="http_502", http=502, timing={"events": 0})
            (where / f"{track}.json").write_text(json.dumps(receipt))
        manifest = dict(id=slug, revision=revisions[slug], policy=plan["output_policy"],
                        concurrency=2, stream_hash=plan["stream_sha256"], assignments=hashes)
        (where / "manifest.json").write_text(json.dumps(manifest))
    return plan, revisions


def demo():
    for failed in (True, False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan, revisions = synthetic_controls(root, failed=failed)
            report = inspect_controls(root, plan, revisions)
            count = sum(v == "ok" for tracks in report.values() for v in tracks.values())
            require(count == (14 if failed else 15), "Unexpected synthetic count")
            passed = gate.passed(report)
            require(passed == (not failed), "Unexpected compatibility verdict")
            verdict = "compatibility only" if passed else "blocked"
            print(f"Synthetic {count}/15: {verdict}. No dispatch.")
    reader, pairs, answers = a1.examples(3)
    del answers[pairs[0].keys[1]]
    answers[pairs[1].keys[0]] = {"error": "invalid"}
    answers[pairs[1].keys[1]] = {"error": "max_tokens"}
    keys = sorted(k for pair in pairs for k in pair.keys)
    slots = {k: dict(trace=answers[k], http=200) if k in answers else None for k in keys}
    slots[pairs[1].keys[1]].update(usage={"output_tokens": 249152},
                                   timing={"events": 2, "first_data_s": 1, "max_gap_s": 2, "elapsed_s": 3})
    report = summary(slots, scored_rows=a1.score(reader, pairs, answers)["rows"])
    details = report.pop("diagnostics")
    print("Synthetic A1 cross-check:", json.dumps(report))
    print("Synthetic length stop:", json.dumps(next(d for d in details if d["status"] == "truncated")))
    print("Private replay checklist and budget worksheet: docs/mts-anshul-health.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", required=True)
    parser.parse_args()
    demo()
