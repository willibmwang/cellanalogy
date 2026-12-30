"""Lock terminal Modal results and replay the paired pilot on the organizer host.

The transport orders traces by requests.jsonl and accounts for each failure.
Only grade() loads the development matrix, after all model locks verify.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from alpha.verify import require
from .. import paired, paired_report
from ..metrics import validate
from ..protocol import digest, encode
from . import paired_batch as batch


def _stage(folder):
    batch._check_directory(folder)
    plan = batch._load(folder / "plan.json")
    require(
        plan.get("stage") == "modal-paired-preview-v1"
        and plan.get("release") == "alpha-003"
        and plan.get("roster_sha256") == paired.ROSTER
        and plan.get("packets_sha256") == paired.MESSAGES
        and plan.get("grader_sha256") == batch.grading_fingerprint(),
        "Expected the frozen Modal preview and reviewed grader",
    )
    models = plan.get("models")
    require(
        isinstance(models, dict) and models
        and all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", m) for m in models)
        and len({m.casefold() for m in models}) == len(models),
        "Expected distinct local model slugs",
    )
    path = folder / "requests.jsonl"
    require(path.is_file() and not path.is_symlink(), "Invalid request file")
    raw = path.read_bytes()
    require(
        sha256(raw).hexdigest() == paired.MESSAGES and len(raw.splitlines()) == paired.N,
        "Changed Modal requests",
    )
    return raw, plan


def _publish(path, data):
    """Publish complete bytes exclusively. Identical replays are safe after interruption."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            try:
                os.link(tmp.name, path)
            except FileExistsError:
                require(
                    not path.is_symlink() and path.is_file() and path.read_bytes() == data,
                    f"Refusing to replace {path.name}",
                )
        finally:
            os.unlink(tmp.name)


def _outcomes(traces):
    require(isinstance(traces, list) and len(traces) == paired.N, "Incomplete Modal trial")
    counts = Counter()
    for trace in traces:
        require(isinstance(trace, dict), "Expected a terminal trace")
        if trace.keys() == {"prediction"}:
            validate(trace["prediction"], 64)
            counts["ok"] += 1
        else:
            code = trace.get("error")
            require(
                trace.keys() == {"error"} and isinstance(code, str)
                and re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", code)
                and code not in {"ok", "in_progress", "pending", "queued", "processing", "running"},
                "Expected a terminal error code",
            )
            counts[code] += 1
    return dict(counts)


def lock(folder, model, traces):
    """Accept exactly one sanitized trace per frozen request, in original packet order."""
    folder = Path(folder)
    _, plan = _stage(folder)
    require(model in plan["models"], "Unplanned Modal model")
    outcomes = _outcomes(traces)
    result = dict(model=model, plan_sha256=digest(plan), traces=traces)
    data = encode(result) + b"\n"
    receipt = dict(
        model=model, plan_sha256=result["plan_sha256"],
        locked_sha256=sha256(data).hexdigest(), outcomes=outcomes,
    )
    _publish(folder / f"{model}.predictions.json", data)
    _publish(folder / f"{model}.lock.json", encode(receipt) + b"\n")
    return receipt


def _locked(folder, model, plan_digest):
    receipt = batch._load(folder / f"{model}.lock.json")
    path = folder / f"{model}.predictions.json"
    require(path.is_file() and not path.is_symlink(), "Missing Modal predictions")
    raw = path.read_bytes()
    require(
        receipt.get("model") == model and receipt.get("plan_sha256") == plan_digest
        and receipt.get("locked_sha256") == sha256(raw).hexdigest(),
        "Changed Modal prediction lock",
    )
    result = json.loads(raw)
    require(
        result.get("model") == model and result.get("plan_sha256") == plan_digest
        and _outcomes(result.get("traces")) == receipt.get("outcomes"),
        "Inconsistent Modal prediction lock",
    )
    return result


def grade(folder):
    """Return the same single-trial scorecard as the native paired pilot."""
    folder = Path(folder)
    raw, plan = _stage(folder)
    plan_digest = digest(plan)
    locked = {model: _locked(folder, model, plan_digest) for model in plan["models"]}
    reader = batch.Reader()
    pairs = paired.build(reader)
    require(paired.serialize(pairs) == raw, "Grading roster differs from submission")
    scores = batch._grade_trial(folder, raw, plan, locked, reader, pairs)
    card = paired_report.scorecard([scores])
    card["release"] = plan["release"]
    if plan.get("stream_sha256"):
        card["output_policy"] = plan["output_policy"]
    batch._comparison(folder, reader, pairs, [scores], card)
    _publish(folder / "scorecard.json", encode(card) + b"\n")
    return card


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        paired_report.display(grade(args.folder))
        print("See robustness-v2.json for Stratified B and 100-seed rank changes.")
        print("Donor-specific generalization claims remain withheld.")
    except (ValueError, OSError) as err:
        parser.exit(1, f"{err}\n")
