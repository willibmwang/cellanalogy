"""Import terminal batch results without connecting to a provider or reading D."""

from collections.abc import Mapping
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
import re

from . import adapter


def _matches(provider, requested, returned):
    if requested == returned:
        return True
    if provider != "openai" or not returned.startswith(requested + "-"):
        return False
    suffix = returned[len(requested) + 1 :]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", suffix):
        return False
    try:
        date.fromisoformat(suffix)
    except ValueError:
        return False
    return True


def _decode(line, row):
    """Return a prediction or a short failure code. Never retain raw messages or reasoning."""
    provider = row["provider"]
    if provider == "openai":
        if line.get("error") is not None:
            code = line["error"].get("code")
            return (
                code
                if code in ("batch_expired", "batch_cancelled", "request_timeout")
                else "errored"
            )
        response = line["response"]
        if response["status_code"] != 200:
            return "http_error"
        reply = response["body"]
    else:
        result = line["result"]
        kind = result["type"]
        if kind in ("errored", "canceled", "expired"):
            return kind
        if kind != "succeeded":
            return "invalid"
        reply = result["message"]

    # Keep billing information for malformed, refused and truncated outputs too.
    n, m, version = adapter.usage(provider, reply)
    row.update(input_tokens=n, output_tokens=m, version=version)
    if provider == "anthropic":
        iterations = reply["usage"].get("iterations") or []
        if any(it["type"] == "fallback_message" for it in iterations) or any(
            block["type"] == "fallback" for block in reply["content"]
        ):
            return "fallback"
    if not _matches(provider, row["model"], version):
        return "model_mismatch"
    if provider == "openai":
        if reply["status"] in ("incomplete", "failed", "cancelled"):
            return reply["status"]
        if any(
            part["type"] == "refusal"
            for item in reply["output"]
            if item["type"] == "message"
            for part in item["content"]
        ):
            return "refusal"
    elif reply["stop_reason"] in ("refusal", "max_tokens", "model_context_window_exceeded"):
        return reply["stop_reason"]

    from ..metrics import validate

    prediction = json.loads(adapter.output(provider, reply, "predict"))
    validate(prediction, 64)
    return prediction


def convert(provider, model, expected_ids, lines):
    """Join decoded result/error records to the original opaque IDs in pilot order."""
    if provider not in ("openai", "anthropic") or not adapter.MODEL.fullmatch(model):
        raise ValueError("Unexpected provider or model")
    ids = list(expected_ids)
    if not ids or any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Expected distinct nonempty custom IDs")
    by_id = dict.fromkeys(ids)
    for line in lines:
        key = line.get("custom_id") if isinstance(line, Mapping) else None
        if not isinstance(key, str) or key not in by_id or by_id[key] is not None:
            raise ValueError("Unknown, missing or duplicate batch result ID")
        by_id[key] = line

    traces, usage_rows = [], []
    for key, line in by_id.items():
        row = dict(
            custom_id=key,
            provider=provider,
            model=model,
            version=None,
            input_tokens=None,
            output_tokens=None,
        )
        try:
            result = "missing" if line is None else _decode(line, row)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            result = "invalid"
        if isinstance(result, str):
            row["status"] = result
            traces.append({"error": result})
        else:
            row["status"] = "ok"
            traces.append({"prediction": result})
        usage_rows.append(row)
    return traces, usage_rows


def write_run(path, model, traces, started, finished, expected_digest):
    """Replay the frozen pilot, checking the exact submitted JSONL before publishing a run."""
    import numpy as np

    from alpha.build import checksum
    from alpha.episodes import SEED
    from alpha.export import Reader
    from ..pilot_catalog import request_packet
    from ..protocol import Episode, assignments, digest, encode
    from ..runner import frozen_prefix, snapshot, source_hashes

    path = Path(path)
    if path.exists():
        raise FileExistsError("Choose a new run directory to preserve prior predictions")
    reader = Reader()
    release = snapshot(reader)
    hasher = sha256()
    records = []
    cases = assignments(reader.tasks(), reader, "pilot")
    for case, trace in zip(cases, traces, strict=True):
        if set(trace) not in ({"error"}, {"prediction"}):
            raise ValueError("Expected one prediction or failure per assignment")
        episode = Episode(reader, case)
        packet = request_packet(episode)
        hasher.update(encode(packet) + b"\n")
        support = episode.support()
        output = dict(
            trace,
            fit_sha256=digest(frozen_prefix(support)),
            query_sha256=digest(episode.query()),
            request_sha256=digest(packet["messages"]),
        )
        records.append(
            encode(
                dict(
                    case=case.matched["id"], support_sha256=digest(support), outputs={model: output}
                )
            )
        )
    if not records or hasher.hexdigest() != expected_digest:
        raise ValueError("Pilot requests differ from the submitted batch")

    path.mkdir(parents=True, mode=0o700)
    predictions = path / "predictions.jsonl.gz"
    with gzip.open(predictions, "xb", compresslevel=1) as stream:
        for record in records:
            stream.write(record + b"\n")
    manifest = dict(
        **release,
        mode="frozen",
        transport="batch",
        requests_sha256=expected_digest,
        config=dict(suite="pilot", visibility="named", context="ab", c_cells=16, seed=SEED),
        models=[model],
        episodes=len(records),
        started=started,
        finished=finished,
        code={
            **source_hashes(),
            "gateway/batch_results.py": checksum(Path(__file__)),
            "gateway/adapter.py": checksum(Path(adapter.__file__)),
        },
        adapter_command_sha256=None,
        seconds_per_phase=None,
        python=platform.python_version(),
        numpy=np.__version__,
        predictions_sha256=checksum(predictions),
    )
    (path / "run.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
