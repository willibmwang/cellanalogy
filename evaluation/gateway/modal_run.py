"""One authenticated Modal Chat Completions attempt per frozen preview request."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
import random
import time
from urllib.parse import urlsplit

from alpha.build import checksum
from alpha.verify import require
from ..protocol import digest, encode
from . import adapter, modal_api, modal_grade
from . import paired_batch as batch
from .batch_pilot import stamp, write


def checked(folder, model):
    raw, plan = modal_grade._stage(folder)
    review = batch._load(folder / "approval.json")
    require(
        review["plan_sha256"] == digest(plan) and review["approval_ref"]
        and review["spending_approved"] is True and review["data_release_approved"] is True,
        "Missing approval for this Modal plan",
    )
    require(plan["api_sha256"] == checksum(Path(modal_api.__file__)), "Changed API adapter")
    job = plan["models"][model]
    bodies = [
        modal_api.make_body(job["repo"], json.loads(line), max_tokens=plan["max_tokens"])
        for line in raw.splitlines()
    ]
    require(
        plan["trials"] == 1 and plan["requests"] == len(bodies) == 118
        and digest(bodies) == job["body_sha256"],
        "Changed request body or budget",
    )
    return plan, bodies


def service_host(plan, model, info):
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


def exchange(host, authorization, body=None):
    """No redirects, tool calls, prompt logging, or reasoning retention."""
    headers = {"Authorization": authorization, "Content-Type": "application/json"}
    with closing(HTTPSConnection(host, timeout=900, context=adapter.tls_context())) as conn:
        if body is None:
            conn.request("GET", "/v1/models", headers=headers)
        else:
            conn.request("POST", "/v1/chat/completions", encode(body), headers)
        res = conn.getresponse()
        delay = res.getheader("Retry-After", "0")
        if res.status != 200:
            return res.status, None, int(delay) if delay.isdigit() else 0
        raw = res.read(adapter.LIMIT + 1)
        require(len(raw) <= adapter.LIMIT, "Response too long")
        return res.status, json.loads(raw), 0


def attempt(path, body, host, authorization, deadline):
    """Reserve before sending. Only an explicit rate rejection permits reattempt."""
    result = path.with_suffix(".json")
    if result.exists():
        record = batch._load(result)
        require(record["body_sha256"] == digest(body), "Changed completed request")
        return record
    record = dict(body_sha256=digest(body), started=stamp())
    pending = path.with_suffix(".pending")
    write(pending, record, new=True)
    retries = 0
    while True:
        if time.monotonic() >= deadline:
            pending.unlink()
            raise TimeoutError("Trial time budget reached")
        usage = {}
        try:
            status, reply, wait = exchange(host, authorization, body)
        except (OSError, HTTPException, ValueError, RecursionError) as exc:
            # The remote may have already generated a response. Never replay.
            trace = {"error": "timeout" if isinstance(exc, TimeoutError) else "transport_error"}
            status = None
            break
        if status == 429:
            retries += 1
            time.sleep(max(wait, random.uniform(1, min(45, 2 ** min(retries, 6)))))
            continue
        if status in (400, 401, 403, 404, 405, 413, 422):
            pending.unlink()
            raise ValueError(f"Rejected before inference (HTTP {status})")
        if status == 200:
            trace, usage = modal_api.decode(body["model"], reply)
        else:
            trace = {"error": f"http_{status}"}
        break
    record.update(trace=trace, usage=usage, finished=stamp(), rate_retries=retries, http=status)
    modal_grade._publish(result, encode(record) + b"\n")
    pending.unlink()
    return record


def run(folder, model, info, authorization, *, concurrency=12, seconds=1800):
    """Record the first request as part of the pilot and then process the rest."""
    plan, bodies = checked(folder, model)
    host = service_host(plan, model, info)
    alias = served_model(plan, model, info)
    bodies = [dict(body, model=alias) for body in bodies]
    where = folder / model
    where.mkdir(mode=0o700, exist_ok=True)
    batch._check_directory(where)
    require(1 <= concurrency <= 32 and 0 < seconds <= 3600, "Invalid execution bounds")
    deadline = time.monotonic() + seconds

    def generate(index):
        return attempt(where / f"{index:03d}", bodies[index], host, authorization, deadline)

    first = generate(0)
    print(model, "initial response", first["http"], first["trace"].get("error", "ok"), flush=True)
    require(first["http"] == 200 and first["trace"].get("error") != "model_mismatch",
            "Check first provider response before continuing")
    require((first["usage"].get("input_tokens") or 0) <= plan["input_bound"],
            "Exceeded planned prompt allowance")
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        records = [first, *pool.map(generate, range(1, len(bodies)))]
    receipt = modal_grade.lock(folder, model, [r["trace"] for r in records])
    print(model, "locked", receipt["outcomes"], flush=True)
    return receipt
