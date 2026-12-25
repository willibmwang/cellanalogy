"""Minimal inference transport. The remote image has no grader, measured D or local state."""

from contextlib import closing
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import random
import time

from . import adapter, modal_api


def exchange(host, authorization, body=None):
    """No redirects, tool calls, prompt logging, or reasoning retention."""
    headers = {"Authorization": authorization, "Content-Type": "application/json"}
    with closing(HTTPSConnection(host, timeout=900, context=adapter.tls_context())) as conn:
        if body is None:
            conn.request("GET", "/v1/models", headers=headers)
        else:
            conn.request("POST", "/v1/chat/completions", adapter.encode(body), headers)
        res = conn.getresponse()
        delay = res.getheader("Retry-After", "0")
        if res.status != 200:
            return res.status, None, int(delay) if delay.isdigit() else 0
        raw = res.read(adapter.LIMIT + 1)
        adapter.check(len(raw) <= adapter.LIMIT)
        return res.status, json.loads(raw), 0


def request(host, authorization, body, deadline, send):
    """Only a definite rate rejection permits another provider request."""
    retries = 0
    while True:
        if time.monotonic() >= deadline:
            return {"rejected": "deadline"}
        usage = {}
        try:
            status, reply, wait = send(host, authorization, body)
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
            return {"rejected": status}
        if status == 200:
            trace, usage = modal_api.decode(body["model"], reply)
        else:
            trace = {"error": f"http_{status}"}
        break
    return dict(trace=trace, usage=usage, rate_retries=retries, http=status)


def invoke(spec, slug, index, body, claims, auth):
    """Bind the destination and every body to the organizer's read-only manifest."""
    target = spec[slug]
    host = target["host"]
    if index == -1 and body is None:
        status, reply, _ = exchange(host, auth)
        return {"available": status == 200 and any(
            m["id"] == target["alias"] for m in reply["data"]
        )}
    adapter.check(type(index) is int and str(index) in target["assignments"])
    adapter.check(sha256(adapter.encode(body)).hexdigest() == target["assignments"][str(index)])
    # Container failures may cause a replay even when Function retries are disabled.
    if not claims.put(f"{slug}/{index}", True, skip_if_exists=True):
        raise RuntimeError("Assignment already claimed. Reconcile before proceeding.")
    print(slug, index, "sending", flush=True)
    outcome = request(host, auth, body, time.monotonic() + 900, exchange)
    print(slug, index, outcome.get("trace", {}).get("error", "rejected" if "rejected" in outcome else "ok"),
          flush=True)
    return outcome


def generate(slug, index, body):
    """Private Modal Function. Never accept a URL or credential as a Function input."""
    import modal

    spec = json.loads(Path(__file__).with_name("assignments.json").read_bytes())
    claims = modal.Dict.from_id(os.environ["CA_CLAIM_ID"])
    return invoke(spec, slug, index, body, claims, os.environ["CA_PROXY_AUTH"])
