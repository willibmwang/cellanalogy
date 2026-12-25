"""Single-attempt native Batch pilot for the six active alpha-003 models."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets

from .adapter import check, cost, encode, messages, request
from .batch_api import Client, IDENTIFIER, ProviderError

PACKETS = "a7efa8499a9cf97aa5adc86c89e5cf8636ed32a92dc015a9c81ef2c93732c864"
N, INPUT, OUTPUT = 101, 22_000, 4096
# USD per million tokens on native global Batch routes, 2026-12-24.
ORIGINAL_PRICES = {
    "openai": {
        "gpt-6.3-astra": (4, 20), "gpt-6.2-sol": (1, 5),
        "gpt-6.1-terra": (0.5, 2.5), "gpt-6-luna": (0.05, 0.25),
    },
    "anthropic": {
        "claude-opus-5-6": (2, 10), "claude-fable-5-2": (4, 20),
        "claude-sonnet-5-6": (1, 5), "claude-haiku-5-5": (0.05, 0.25),
    },
}
# Preserve the signed-off request hashes and costs of the original submission.
# The analysis set was narrowed after launch. Excluded models cannot be submitted again.
EXCLUDED = frozenset({"gpt-6-luna", "claude-haiku-5-5"})
PRICES = {
    provider: {name: rates for name, rates in group.items() if name not in EXCLUDED}
    for provider, group in ORIGINAL_PRICES.items()
}
ACTIVE_MODELS = tuple(name for group in PRICES.values() for name in group)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def spec(provider, model):
    a, b = ORIGINAL_PRICES[provider][model]
    return dict(input_rate=a, output_rate=b)


def payload(provider, model, raw, ids):
    check(model in ORIGINAL_PRICES[provider] and sha256(raw).hexdigest() == PACKETS)
    check(len(ids) == N)
    return native_payload(provider, model, raw, ids)


def native_payload(provider, model, raw, ids, *, allow_donor=False):
    """Format a previously pinned pilot or paired roster using identical provider settings."""
    check(len(ids) == len(set(ids)) and all(
        re.fullmatch("[a-f0-9]{32}", v) for v in ids
    ))
    records = []
    for ident, line in zip(ids, raw.splitlines(), strict=True):
        system, user = messages(json.loads(line), "predict", allow_donor=allow_donor)
        _, url, _, body = request(provider, model, OUTPUT, system, user, "")
        if provider == "openai":
            # No shared cache or implicit write surcharge between independent episodes.
            body["prompt_cache_options"] = {"mode": "explicit"}
            records.append(dict(custom_id=ident, method="POST", url=url, body=body))
        else:
            records.append(dict(custom_id=ident, params=body))
        check(len(encode(body)) <= INPUT)
    if provider == "openai":
        return b"".join(encode(record) + b"\n" for record in records)
    return encode({"requests": records})


def plan(raw, ids, *, historical=False):
    models = {}
    for provider, group in (ORIGINAL_PRICES if historical else PRICES).items():
        for model in group:
            body = payload(provider, model, raw, ids)
            rates = spec(provider, model)
            models[model] = dict(provider=provider, calls=N, **rates,
                                 reserved_micro=N * cost(rates, INPUT, OUTPUT),
                                 body_sha256=sha256(body).hexdigest())
    return dict(stage="direct_pilot", release="alpha-003", packets_sha256=PACKETS,
                transport="native_batch", models=models, input_bound=INPUT,
                max_output_tokens=OUTPUT, reserved_micro=sum(x["reserved_micro"] for x in models.values()))


def write(path, data, *, new=False):
    tmp = path.with_suffix(".part-" + secrets.token_hex(8)) if not new else path
    with tmp.open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    if not new:
        tmp.replace(path)


def prepare(folder):
    from alpha.export import Reader
    from ..pilot_catalog import catalog

    raw = b"".join(encode(p) + b"\n" for _, p in catalog(Reader()))
    ids = [secrets.token_hex(16) for _ in range(N)]
    manifest = plan(raw, ids)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    (folder / "requests.jsonl").write_bytes(raw)
    write(folder / "ids.json", ids, new=True)
    write(folder / "plan.json", manifest, new=True)
    write(folder / "approval.json", dict(
        plan_sha256=sha256(encode(manifest)).hexdigest(), data_release_approved=False,
        spending_approved=False, approval_ref="", usd_cap=0,
    ), new=True)
    print("Prepared", N * len(manifest["models"]), "requests. Reserved USD",
          manifest["reserved_micro"] / 1e6, "if approved.")


def reviewed(folder):
    check(not folder.is_symlink() and folder.stat().st_mode & 0o077 == 0)
    raw = (folder / "requests.jsonl").read_bytes()
    ids = json.loads((folder / "ids.json").read_bytes())
    saved = json.loads((folder / "plan.json").read_bytes())
    manifest = plan(raw, ids, historical=bool(EXCLUDED.intersection(saved["models"])))
    check(manifest == saved)
    approval = json.loads((folder / "approval.json").read_bytes())
    check(approval["plan_sha256"] == sha256(encode(manifest)).hexdigest())
    check(approval["spending_approved"] is True and approval["data_release_approved"] is True)
    check(type(approval["usd_cap"]) in (float, int)
          and manifest["reserved_micro"] / 1e6 <= approval["usd_cap"] <= 55)
    check(bool(approval["approval_ref"].strip()))
    return raw, ids, manifest


def update(receipt, info):
    check(IDENTIFIER.fullmatch(info["id"]) and info["id"] == receipt.get("id", info["id"]))
    status = info.get("processing_status") or info["status"]
    check(IDENTIFIER.fullmatch(status))
    counts = {k: v for k, v in (info.get("request_counts") or {}).items()
              if k in {"total", "completed", "failed", "processing", "succeeded",
                       "errored", "expired", "canceled"} and type(v) is int}
    errors = (info.get("errors") or {}).get("data", [])
    codes = Counter(e.get("code") for e in errors if IDENTIFIER.fullmatch(e.get("code") or ""))
    receipt.update(id=info["id"], status=status, counts=counts, checked=stamp(), errors=dict(codes))
    for field in ("created_at", "completed_at", "ended_at", "expires_at"):
        if info.get(field):
            receipt[field] = info[field]


def submit_once(path, client, model, body, budget, *, count=N):
    check(model in PRICES[client.provider])
    r = dict(provider=client.provider, model=model, started=stamp(), status="reserved",
             reserved_micro=budget, body_sha256=sha256(body).hexdigest(), requests=count)
    # A durable exclusive reservation before either POST. Interrupted jobs require reconciliation.
    write(path, r, new=True)
    try:
        if client.provider == "openai":
            r["input_file_id"] = client.upload(body)
            r["status"] = "uploaded"
            write(path, r)
        r["status"] = "submitting"
        write(path, r)
        response = client.create(body, r.get("input_file_id"))
        update(r, response)
        write(path, r)
    except ProviderError as exc:
        r.update(http=exc.status, code=exc.code, tags=exc.tags, phase=r["status"])
        r["status"] = "rejected" if exc.status in (400, 401, 402, 403, 404, 413, 422, 429) else "unknown"
        write(path, r)
        raise
    return r


def collect(folder, client, info, ids, receipt):
    from .batch_results import convert, write_run

    model = receipt["model"]
    destination = folder / model
    check(receipt["id"] == info["id"])
    if destination.exists():
        return
    traces, usage = convert(client.provider, model, ids, client.results(info))
    check(any(row["status"] != "missing" for row in usage))
    write(folder / (model + ".usage.json"), usage)
    write_run(destination, model, traces, receipt["started"], stamp(), PACKETS)
    print(model, dict(Counter(row["status"] for row in usage)), flush=True)


def run(folder, action, provider, client):
    check(client.provider == provider and action in ("submit", "check", "status", "collect"))
    raw, ids, manifest = reviewed(folder)
    if action == "submit":
        check(set(manifest["models"]) == set(ACTIVE_MODELS))
    for model in PRICES[provider]:
        path = folder / (model + ".json")
        budget = manifest["models"][model]["reserved_micro"]
        try:
            if action == "check":
                print(model, N, "reserved USD", budget / 1e6)
                continue
            if not path.exists():
                if action != "submit":
                    print(model, "unsent")
                    continue
                r = submit_once(path, client, model, payload(provider, model, raw, ids), budget)
            else:
                r = json.loads(path.read_bytes())
                check(r["body_sha256"] == manifest["models"][model]["body_sha256"])
            if action in ("status", "collect") and r.get("id"):
                info = client.status(r["id"])
                update(r, info)
                write(path, r)
                if action == "collect" and r["status"] in ("completed", "ended", "expired", "cancelled"):
                    collect(folder, client, info, ids, r)
            print(model, r["status"], r.get("counts", {}), r.get("errors", {}), flush=True)
        except ProviderError as exc:
            print(model, exc, flush=True)
            if action == "submit" and (exc.status in (401, 402) or "balance" in exc.tags
                                       or "billing" in exc.tags or "scope" in exc.tags):
                break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "check", "submit", "status", "collect"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--provider", choices=PRICES)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare":
        return prepare(args.folder)
    check(args.provider in PRICES)
    if args.action == "check":
        reviewed(args.folder)
        print("Plan and budget verified.")
        return
    check(args.live)
    from .adapter import KEYS
    run(args.folder, args.action, args.provider, Client(args.provider, os.environ[KEYS[args.provider]]))


if __name__ == "__main__":
    main()
