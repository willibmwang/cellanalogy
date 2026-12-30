"""Native Batch for the exact reconstructed 59-pair preview. Offline by default."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import secrets

from alpha.export import Reader
from alpha.build import checksum
from alpha.verify import require
from .. import paired, paired_report, paired_score
from ..protocol import digest
from . import batch_pilot as pilot
from .adapter import KEYS, cost
from .batch_api import Client, ProviderError
from .batch_results import convert

DEFAULT_MODELS = ("gpt-6.3-astra", "claude-opus-5-6")
PROVIDER = {model: p for p, models in pilot.PRICES.items() for model in models}
TERMINAL = {"completed", "ended", "expired", "cancelled", "failed"}


def _load(path):
    require(path.is_file() and not path.is_symlink(), f"Expected a regular {path.name} file")
    return json.loads(path.read_bytes())


def _check_directory(folder):
    require(
        folder.is_dir() and not folder.is_symlink() and not folder.stat().st_mode & 0o077,
        "Use a private organizer directory (0700)",
    )


def grading_fingerprint():
    """Bind decisions, validation and calibration to the version reviewed before submission."""
    base = Path(paired_score.__file__).parent
    paths = (
        "paired_score.py",
        "paired.py",
        "analysis.py",
        "calibration.py",
        "metrics.py",
        "mmd.py",
        "worker.py",
        "protocol.py",
        "gateway/batch_results.py",
        "gateway/adapter.py",
        "../tools/audit_paired_plan.py",
        "../tools/reconstruct_pairs.py",
    )
    return digest({name: checksum(base / name) for name in paths})


def payload(model, raw, ids):
    require(model in PROVIDER and len(ids) == paired.N, "Wrong model or request count")
    require(sha256(raw).hexdigest() == paired.MESSAGES, "Wrong paired message digest")
    return pilot.native_payload(PROVIDER[model], model, raw, ids, allow_donor=True)


def plan(raw, ids, models, controls):
    require(
        models and len(set(models)) == len(models) and set(models) <= PROVIDER.keys(),
        "Select distinct retained model IDs",
    )
    jobs = {}
    for model in models:
        body = payload(model, raw, ids)
        provider = PROVIDER[model]
        rates = pilot.spec(provider, model)
        jobs[model] = dict(
            provider=provider,
            calls=paired.N,
            **rates,
            reserved_micro=paired.N * cost(rates, pilot.INPUT, pilot.OUTPUT),
            body_sha256=sha256(body).hexdigest(),
        )
    return dict(
        stage="paired-preview-v1",
        release="alpha-003",
        transport="native_batch",
        arm_pairs=paired.ARM_COUNTS,
        roster_sha256=paired.ROSTER,
        packets_sha256=paired.MESSAGES,
        controls_sha256=digest(controls),
        grader_sha256=grading_fingerprint(),
        models=jobs,
        input_bound=pilot.INPUT,
        max_output_tokens=pilot.OUTPUT,
        reserved_micro=sum(j["reserved_micro"] for j in jobs.values()),
    )


def prepare(folder, models=DEFAULT_MODELS, *, trials=1):
    """Build and audit locally. Only frozen wire messages enter the provider payloads."""
    require(trials in (1, paired_report.TRIALS), "Expected a pilot or three trials")
    if folder.exists():
        raise FileExistsError("Choose a new paired stage")
    reader = Reader()
    pairs = paired.build(reader)
    raw = paired.serialize(pairs)
    controls = paired_score.controls(reader, pairs)["summary"]
    ids = [[secrets.token_hex(16) for _ in range(paired.N)] for _ in range(trials)]
    plans = [plan(raw, keys, models, controls) for keys in ids]
    if trials == 1:
        _write_trial(folder, plans[0], ids[0], raw, controls)
        return plans[0]
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    (folder / ".gitignore").write_text("*\n")
    series = _series(plans)
    for path, manifest, keys in zip(_trial_dirs(folder), plans, ids, strict=True):
        _write_trial(path, dict(manifest, series_sha256=digest(series)), keys, raw, controls)
    pilot.write(folder / "series.json", series, new=True)
    return series


def _trial_dirs(folder):
    return [folder / f"trial-{n + 1}" for n in range(paired_report.TRIALS)]


def _series(plans):
    """Bind the three stages and reporting rule before results are available."""
    return dict(
        schema=paired_report.SCHEMA,
        report_sha256=checksum(Path(paired_report.__file__)),
        plans_sha256=[digest(p) for p in plans],
        reserved_micro=sum(p["reserved_micro"] for p in plans),
    )


def _write_trial(folder, manifest, ids, raw, controls):
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    (folder / ".gitignore").write_text("*\n")
    with (folder / "requests.jsonl").open("xb") as stream:
        stream.write(raw)
    for name, data in (("ids", ids), ("controls", controls), ("plan", manifest)):
        pilot.write(folder / f"{name}.json", data, new=True)
    pilot.write(
        folder / "approval.json",
        dict(
            plan_sha256=digest(manifest),
            data_release_approved=False,
            spending_approved=False,
            approval_ref="",
            usd_cap=0,
        ),
        new=True,
    )


def verify(folder, *, authorize=False, retrieval=False):
    """Recreate every provider payload and check the complete stage before any upload."""
    _check_directory(folder)
    manifest = _load(folder / "plan.json")
    controls = _load(folder / "controls.json")
    ids = _load(folder / "ids.json")
    require(not (folder / "requests.jsonl").is_symlink(), "Invalid request path")
    raw = (folder / "requests.jsonl").read_bytes()
    expected = plan(raw, ids, list(manifest["models"]), controls)
    if "series_sha256" in manifest:
        if retrieval and not authorize:
            expected["series_sha256"] = manifest["series_sha256"]
        else:
            expected["series_sha256"] = digest(_load(folder.parent / "series.json"))
    if retrieval and not authorize:
        # Retrieving expiring results must not depend on having the old grader checked out.
        expected["grader_sha256"] = manifest["grader_sha256"]
    require(
        expected["grader_sha256"] == manifest["grader_sha256"],
        "Grader changed. Restore the reviewed version before submission or scoring.",
    )
    require(digest(manifest) == digest(expected), "Paired plan changed")
    require(controls["passed"] is True, "Local controls did not separate in every arm")
    if authorize:
        approval = _load(folder / "approval.json")
        require(approval["plan_sha256"] == digest(manifest), "Approval is for a different plan")
        require(
            approval["spending_approved"] is True
            and approval["data_release_approved"] is True
            and isinstance(approval["approval_ref"], str)
            and approval["approval_ref"].strip(),
            "New data release and spend approval required for this paired stage",
        )
        cap = approval["usd_cap"]
        require(
            type(cap) in (int, float)
            and math.isfinite(cap)
            and cap >= manifest["reserved_micro"] / 1e6,
            "Insufficient paired stage cap",
        )
    return raw, ids, manifest


def _receipt(path, model, job):
    receipt = _load(path)
    require(
        receipt["model"] == model
        and receipt["provider"] == job["provider"]
        and receipt["body_sha256"] == job["body_sha256"]
        and receipt["requests"] == job["calls"]
        and receipt["reserved_micro"] == job["reserved_micro"],
        "Batch receipt does not match the planned requests",
    )
    return receipt


def _collect(folder, client, info, receipt, manifest, ids):
    """Import by opaque ID, preserving failures. Do not read the development matrices."""
    model = receipt["model"]
    path = folder / f"{model}.predictions.json"
    lines = list(client.results(info))
    counts = receipt.get("counts", {})
    successes = counts.get("completed", counts.get("succeeded", 0))
    require(
        len(lines) >= successes and (lines or receipt["status"] not in {"completed", "ended"}),
        "Incomplete result download. Retry collection without resubmitting.",
    )
    traces, usage = convert(client.provider, model, ids, lines)
    result = dict(
        plan_sha256=digest(manifest),
        model=model,
        batch_id=receipt["id"],
        traces=traces,
        usage=usage,
    )
    # An interrupted import may have finished writing before its receipt was updated.
    if path.exists():
        require(_load(path) == result, "Refusing to overwrite earlier batch results")
    else:
        pilot.write(path, result, new=True)
    receipt["locked_sha256"] = checksum(path)
    receipt["outcomes"] = dict(Counter(r["status"] for r in usage))
    receipt["collected"] = pilot.stamp()


def run(folder, action, client):
    """Provider calls are limited to a reviewed stage and a single named provider."""
    require(action in ("submit", "status", "collect"), "Unknown provider operation")
    if action == "submit" and (folder.parent / "series.json").exists():
        require(folder in _trial_dirs(folder.parent), "Unexpected trial directory")
        _verify_trials(folder.parent)
    raw, ids, manifest = verify(folder, authorize=action == "submit", retrieval=action != "submit")
    jobs = {m: j for m, j in manifest["models"].items() if j["provider"] == client.provider}
    require(jobs, "No planned jobs for that provider")
    for model, job in jobs.items():
        path = folder / f"{model}.receipt.json"
        if not path.exists():
            if action != "submit":
                print(model, "unsent")
                continue
            receipt = pilot.submit_once(
                path, client, model, payload(model, raw, ids), job["reserved_micro"], count=paired.N
            )
        else:
            receipt = _receipt(path, model, job)
            require(receipt.get("id"), "Prior submission has no confirmed ID. Reconcile it first.")
            if action != "submit" and "locked_sha256" not in receipt:
                info = client.status(receipt["id"])
                pilot.update(receipt, info)
                if action == "collect" and receipt["status"] in TERMINAL:
                    _collect(folder, client, info, receipt, manifest, ids)
                pilot.write(path, receipt)
        print(model, receipt["status"], receipt.get("outcomes", receipt.get("counts", {})))


def _locked(folder, ids, manifest):
    """Check every model lock before opening the grader or looking at any scores."""
    locks = {}
    for model, job in manifest["models"].items():
        receipt = _receipt(folder / f"{model}.receipt.json", model, job)
        path = folder / f"{model}.predictions.json"
        require(
            receipt["status"] in TERMINAL
            and receipt.get("locked_sha256")
            and checksum(path) == receipt["locked_sha256"],
            "Missing or changed predictions",
        )
        result = _load(path)
        require(
            result["plan_sha256"] == digest(manifest)
            and result["model"] == model
            and result["batch_id"] == receipt["id"]
            and len(result["traces"]) == paired.N
            and [r["custom_id"] for r in result["usage"]] == ids,
            "Inconsistent prediction lock",
        )
        locks[model] = result
    return locks


def grade(folder):
    """Original standalone entry point. A series is always graded together."""
    raw, ids, manifest = verify(folder)
    require("series_sha256" not in manifest, "Use the series root for scoring")
    locked = _locked(folder, ids, manifest)
    reader = Reader()
    pairs = paired.build(reader)
    require(paired.serialize(pairs) == raw, "Grading roster differs from submission")
    return _grade_trial(folder, raw, manifest, locked, reader, pairs)


def _grade_trial(folder, raw, manifest, locked, reader, pairs):
    keys = [sha256(line).hexdigest() for line in raw.splitlines()]
    scores = {}
    for model, run_data in locked.items():
        predictions = dict(zip(keys, run_data["traces"], strict=True))
        scores[model] = paired_score.score(reader, pairs, predictions)
    paired_score.add_ranks(scores)
    report = dict(
        plan_sha256=digest(manifest),
        grader_sha256=manifest["grader_sha256"],
        predictions_sha256={m: digest(data) for m, data in locked.items()},
        models=scores,
    )
    path = folder / "scores.json"
    if path.exists():
        require(_load(path) == report, "Refusing to overwrite different paired scores")
    else:
        pilot.write(path, report, new=True)
    return scores


def _verify_trials(folder, *, locked=False):
    """Check the complete panel before any trial is graded against hidden targets."""
    _check_directory(folder)
    require(not (folder.parent / "series.json").exists(), "Use the series root for scoring")
    series = (folder / "series.json").exists()
    paths = _trial_dirs(folder) if series else [folder]
    plans, inputs = [], []
    request_ids, batch_ids = set(), set()
    for path in paths:
        raw, ids, manifest = verify(path)
        require(("series_sha256" in manifest) == series, "Expected a complete series")
        if plans:
            require(manifest["models"].keys() == plans[0]["models"].keys(), "Different model panels")
            require(manifest["controls_sha256"] == plans[0]["controls_sha256"], "Different controls")
        require(request_ids.isdisjoint(ids), "Repeated request IDs across trials")
        request_ids.update(ids)
        plans.append(manifest)
        if locked:
            predictions = _locked(path, ids, manifest)
            for name, data in predictions.items():
                key = (manifest["models"][name]["provider"], data["batch_id"])
                require(key[1] and key not in batch_ids, "Missing or repeated provider batch")
                batch_ids.add(key)
            inputs.append((path, raw, manifest, predictions))
    if series:
        base_plans = [{k: v for k, v in p.items() if k != "series_sha256"} for p in plans]
        require(_load(folder / "series.json") == _series(base_plans), "Trial plan or reporter changed")
    return inputs, plans


def _comparison(folder, reader, pairs, trials, card):
    """Require a separate, reproducible Stratified B and ranking comparison for each scorecard."""
    from ..paired_robustness import audit

    comparison = audit(reader, pairs, trials)
    comparison["scorecard_sha256"] = digest(card)
    path = folder / "robustness-v2.json"
    if path.exists():
        require(_load(path) == comparison, "Refusing to overwrite a different comparison")
    else:
        pilot.write(path, comparison, new=True)


def report(folder):
    """Regrade locked predictions offline. Never replace an earlier score artifact."""
    inputs, plans = _verify_trials(folder, locked=True)
    reader = Reader()
    pairs = paired.build(reader)
    raw = paired.serialize(pairs)
    require(all(t[1] == raw for t in inputs), "Grading roster differs from submission")
    trials = [_grade_trial(*trial, reader, pairs) for trial in inputs]
    card = paired_report.scorecard(trials)
    card["release"] = plans[0]["release"]
    path = folder / "scorecard.json"
    if path.exists():
        require(_load(path) == card, "Refusing to overwrite a different scorecard")
    _comparison(folder, reader, pairs, trials, card)
    if not path.exists():
        pilot.write(path, card, new=True)
    return card


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("prepare", "check", "submit", "status", "collect", "score")
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--models", nargs="+", choices=tuple(PROVIDER), help="Only for prepare")
    parser.add_argument("--trials", type=int, choices=(1, paired_report.TRIALS), help="Only for prepare")
    parser.add_argument("--provider", choices=pilot.PRICES)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    online = args.action in ("submit", "status", "collect")
    if online != args.live or online != bool(args.provider):
        parser.error("Specify --provider and --live only for submit, status or collect")
    if (args.models or args.trials) and args.action != "prepare":
        parser.error("--models and --trials are only for prepare")
    try:
        if online:
            token = os.environ.get(KEYS[args.provider])
            require(token, "Missing provider credential")
            run(args.folder, args.action, Client(args.provider, token))
        elif args.action == "score":
            paired_report.display(report(args.folder))
            print("See robustness-v2.json for Stratified B and 100-seed rank changes.")
            print("Donor-specific generalization claims remain withheld.")
        else:
            if args.action == "prepare":
                prepare(args.folder, args.models or DEFAULT_MODELS, trials=args.trials or 1)
            _, plans = _verify_trials(args.folder)
            print(
                "Offline validation passed.",
                len(plans), "trial(s),", paired.N * len(plans),
                "requests per model.",
                "Planned USD reservation:",
                sum(p["reserved_micro"] for p in plans) / 1e6,
            )
            for model in plans[0]["models"]:
                print(model, "USD", sum(p["models"][model]["reserved_micro"] for p in plans) / 1e6)
    except (ValueError, OSError, ProviderError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
