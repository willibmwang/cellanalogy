"""One authenticated Modal Chat Completions attempt per frozen preview request."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from urllib.parse import urlsplit

from alpha.build import checksum
from alpha.verify import require
from ..protocol import digest, encode
from . import modal_api, modal_format, modal_grade, modal_stream, modal_validation, modal_worker
from . import paired_batch as batch
from .batch_pilot import stamp, write
from .modal_worker import exchange


def checked(folder, model, service=None):
    raw, plan = modal_grade._stage(folder)
    review = batch._load(folder / "approval.json")
    require(
        review["plan_sha256"] == digest(plan) and review["approval_ref"]
        and review["spending_approved"] is True and review["data_release_approved"] is True,
        "Missing approval for this Modal plan",
    )
    require(plan["api_sha256"] == checksum(Path(modal_api.__file__)), "Changed API adapter")
    policy = plan.get("output_policy", "provider_default")
    if policy == modal_format.STREAM_POLICY:
        check_stream_policy(plan)
        modal_validation.check_trial(folder, plan, review, model, service)
    job = plan["models"][model]
    bodies = [
        modal_format.request_body(job["repo"], json.loads(line), policy, plan["max_tokens"])
        for line in raw.splitlines()
    ]
    require(
        plan["trials"] == 1 and plan["requests"] == len(bodies) == 118
        and digest(bodies) == job["body_sha256"],
        "Changed request body or budget",
    )
    return plan, bodies


def check_stream_policy(plan):
    require(plan["stream_sha256"] == checksum(Path(modal_stream.__file__))
            and plan["concurrency"] == 2 and plan["max_tokens"] is None
            and (plan["first_data_seconds"], plan["idle_seconds"], plan["wall_seconds"])
            == (900, 600, 3600), "Changed streaming policy or transport")


def service_host(plan, model, info):
    if plan.get("output_policy") == modal_format.STREAM_POLICY:
        check_stream_policy(plan)
    job = plan["models"][model]
    url = urlsplit(info["service_url"])
    require(
        info["environment_name"] == plan["environment"]
        and info["name"] == plan["endpoint_prefix"] + model
        and info["requires_proxy_auth"] is True and info["serving_mode"] == job["mode"]
        and info["repo_id"] == job["repo"] and info["status"] == "live"
        and url.scheme == "https" and url.hostname and url.hostname.endswith(".modal.direct")
        and url.netloc == url.hostname and url.path in ("", "/") and not url.query and not url.fragment,
        "Unexpected Modal service",
    )
    return url.hostname


def served_model(plan, model, info):
    """Dedicated endpoints serve an alias. The registered repo is checked separately."""
    if plan["models"][model]["mode"] == "dedicated":
        require(info["model_name"] == plan["endpoint_prefix"] + model, "Unexpected alias")
        return info["model_name"]
    return plan["models"][model]["repo"]


def attempt(path, body, host, authorization, deadline, *, submit=None):
    """Reserve before sending. Only an explicit rate rejection permits reattempt."""
    result = path.with_suffix(".json")

    def existing():
        record = batch._load(result)
        require(record["body_sha256"] == digest(body), "Changed completed request")
        return record

    if result.exists():
        return existing()
    record = dict(body_sha256=digest(body), started=stamp())
    pending = path.with_suffix(".pending")
    write(pending, record, new=True)
    # A competing process may have published after the first check and released its claim.
    if result.exists():
        pending.unlink()
        return existing()
    if submit is None:
        outcome = modal_worker.request(host, authorization, body, deadline, exchange)
    elif time.monotonic() >= deadline:
        outcome = {"rejected": "deadline"}
    else:
        outcome = submit(int(path.name), body)
    if "rejected" in outcome:
        pending.unlink()
        if outcome["rejected"] == "deadline":
            raise TimeoutError("Trial time budget reached")
        raise ValueError(f"Rejected before inference (HTTP {outcome['rejected']})")
    record.update(outcome, finished=stamp())
    modal_grade._publish(result, encode(record) + b"\n")
    pending.unlink()
    return record


def stream_window(plan):
    waves = 1 + (plan["requests"] - 1 + plan["concurrency"] - 1) // plan["concurrency"]
    return waves * (plan["wall_seconds"] + 300)


def _stream_records(pool, generate, first, folder, model, plan):
    """Read receipts in packet order, keeping at most two generations outstanding."""
    records = [first]
    pending = deque()
    failed = False
    while len(records) < plan["requests"]:
        # After a 5xx wait for the next result alone. A second failure then
        # leaves no queued work, even if the two responses arrived out of order.
        width = 1 if failed else plan["concurrency"]
        while len(pending) < width and len(records) + len(pending) < plan["requests"]:
            pending.append(pool.submit(generate, len(records) + len(pending)))
        record = pending.popleft().result()
        records.append(record)
        service_error = 500 <= (record["http"] or 0) < 600
        if failed and service_error and len(records) < plan["requests"]:
            # Replaying saved receipts recreates the same pause on restart.
            token = digest([digest(plan), model, len(records) - 1, records[-2:]])
            reviewed = batch._load(folder / "approval.json").get("reviewed_service_pauses", [])
            require(isinstance(reviewed, list) and token in reviewed,
                    f"Repeated service failures for {model}. Review before resuming: {token}")
            failed = False
        else:
            failed = service_error
    return records


def run(folder, model, info, authorization, *, concurrency=12, seconds=1800, submit=None):
    """Record the first request as part of the pilot and then process the rest."""
    plan, bodies = checked(folder, model, info)
    host = service_host(plan, model, info)
    alias = served_model(plan, model, info)
    bodies = [dict(body, model=alias) for body in bodies]
    where = folder / model
    where.mkdir(mode=0o700, exist_ok=True)
    batch._check_directory(where)
    limit = 10800 if submit is not None else 3600
    streaming = plan.get("output_policy") == modal_format.STREAM_POLICY
    if streaming:
        require(submit is not None and concurrency == plan["concurrency"], "Use the streaming App")
        # The first request is serial. Leave room for one full wall budget per wave.
        limit = stream_window(plan)
    require(1 <= concurrency <= 32 and 0 < seconds <= limit, "Invalid execution bounds")
    deadline = time.monotonic() + seconds

    def generate(index):
        return attempt(where / f"{index:03d}", bodies[index], host, authorization, deadline, submit=submit)

    resumed = submit is not None and (where / "000.json").is_file()
    first = generate(0)
    print(model, "initial response", first["http"], first["trace"].get("error", "ok"), flush=True)
    error = first["trace"].get("error")
    if streaming:
        require(first["http"] == 200 and first["trace"].keys() == {"prediction"},
                "Check first streaming response before continuing")
        modal_grade.validate(first["trace"]["prediction"], 64)
    else:
        require((first["http"] == 200 and error != "model_mismatch")
                or (resumed and error in {"timeout", "transport_error"}),
                "Check first provider response before continuing")
    require((first["usage"].get("input_tokens") or 0) <= plan["input_bound"],
            "Exceeded planned prompt allowance")
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        if streaming:
            records = _stream_records(pool, generate, first, folder, model, plan)
        else:
            records = [first, *pool.map(generate, range(1, len(bodies)))]
    receipt = modal_grade.lock(folder, model, [r["trace"] for r in records])
    print(model, "locked", receipt["outcomes"], flush=True)
    return receipt
