"""Minimal inference transport. The remote image has no grader, measured D or local state."""

from contextlib import closing
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import random
import re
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


def invalid_details(reply):
    """Describe a rejection without saving model text, cell values or reasoning.

    This runs only after a strict rejection. Never pass an extracted array to the grader.
    """
    choices = reply.get("choices") if isinstance(reply, dict) else None
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return {"envelope": "choices"}
    choice = choices[0]
    msg = choice.get("message")
    if not isinstance(msg, dict):
        return {"envelope": "message"}
    details = {
        "stop": choice.get("finish_reason") == "stop",
        "assistant": msg.get("role", "assistant") == "assistant",
        "tools": bool(msg.get("tool_calls") or msg.get("function_call")),
    }
    text = msg.get("content")
    if not isinstance(text, str):
        return dict(details, content="parts" if isinstance(text, list) else "missing_or_nontext")
    text = text.strip()
    if not text:
        return dict(details, content="empty")
    fence = re.fullmatch(r"```(?:json)?[ \t]*\r?\n(.*)\r?\n[ \t]*```", text, re.I | re.S)
    details["fenced"] = bool(fence)
    try:
        value = json.loads(fence.group(1) if fence else text)
    except (ValueError, RecursionError):
        return dict(details, content="not_json", starts_array=text.startswith("["),
                    ends_array=text.endswith("]"), has_code_block="```" in text)
    if not isinstance(value, list):
        return dict(details, content="object" if isinstance(value, dict) else "scalar")
    details.update(content="array", rows=len(value))
    if not all(isinstance(row, list) for row in value):
        return dict(details, counts="not_rows")
    details["widths"] = [len(row) for row in value[:8]]
    if any(type(v) is not int for row in value for v in row):
        return dict(details, counts="not_integers")
    if any(v < 0 or v > 2**31 - 1 for row in value for v in row):
        return dict(details, counts="out_of_range")
    return dict(details, counts="in_range")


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
    outcome = dict(trace=trace, usage=usage, rate_retries=retries, http=status)
    if status == 200 and trace == {"error": "invalid"}:
        outcome["diagnostic"] = invalid_details(reply)
    return outcome


def invoke(spec, slug, index, body, claims, auth):
    """Bind the destination and every body to the organizer's read-only manifest."""
    target = spec[slug]
    host = target["host"]
    if index == -1 and body is None:
        status, reply, _ = exchange(host, auth)
        if status in (429, 502, 503, 504):
            return {"available": False, "transient": True}
        return {"available": status == 200 and any(
            m["id"] == target["alias"] for m in reply["data"]
        )}
    adapter.check(type(index) is int and str(index) in target["assignments"])
    adapter.check(sha256(adapter.encode(body)).hexdigest() == target["assignments"][str(index)])
    # Container failures may cause a replay even when Function retries are disabled.
    if not claims.put(f"{slug}/{index}", True, skip_if_exists=True):
        raise RuntimeError("Assignment already claimed. Reconcile before proceeding.")
    print(slug, index, "sending", flush=True)
    if body.get("stream") is True:
        from . import modal_stream
        outcome = modal_stream.request(host, auth, body)
    else:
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
