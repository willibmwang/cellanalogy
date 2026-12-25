"""Trusted adapter. Run by absolute path from evaluation.runner, with an isolated cwd."""

import argparse
from contextlib import closing
from decimal import Decimal, ROUND_UP
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
import sqlite3
import ssl
import sys
from time import monotonic

KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "google": "GEMINI_API_KEY"}
LIMIT = 1 << 20
MICRO = 1_000_000
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,127}")
PROMPT = (
    "Use only this observation. Follow its objective and schema. Do not use tools or external data. "
    "Return only the requested JSON object."
)


def encode(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()


def check(condition):
    if not condition:
        raise ValueError("Invalid or unauthorized request")


def positive(x):
    return type(x) is int and 0 < x < 10**9


def price(value):
    check(type(value) in (int, float) and 0 < value < 10**9)
    return Decimal(str(value))


def cost(spec, tokens_in, tokens_out):
    """Round up each call to integer microdollars. Prices are USD per million tokens."""
    amount = price(spec["input_rate"]) * tokens_in + price(spec["output_rate"]) * tokens_out
    return int(amount.to_integral_value(rounding=ROUND_UP))


def ceiling(config, provider, phase):
    spec = config["models"][provider]
    return cost(spec, spec["input_bound"], config["output_limits"][phase] + spec["extra_output_bound"])


def validate(config):
    """Allow quotes before approval. Never accept credentials or custom endpoints in a config."""
    check(
        set(config)
        == {
            "stage",
            "approval_ref",
            "data_release_approved",
            "spending_approved",
            "pilot_reviewed",
            "usd_cap",
            "calls_per_family",
            "output_limits",
            "models",
        }
    )
    check(config["stage"] in ("direct_pilot", "rehearsal_pilot", "scale"))
    check(set(config["models"]) == set(KEYS))
    check(set(config["output_limits"]) == set(config["calls_per_family"]) == {"predict", "decide"})
    check(all(positive(v) for v in config["output_limits"].values()))
    check(all(type(v) is int and 0 <= v < 10**7 for v in config["calls_per_family"].values()))
    for spec in config["models"].values():
        check(set(spec) == {"model", "input_bound", "extra_output_bound", "input_rate", "output_rate"})
        check(MODEL.fullmatch(spec["model"]) and "latest" not in spec["model"].lower())
        check(positive(spec["input_bound"]))
        check(type(spec["extra_output_bound"]) is int and 0 <= spec["extra_output_bound"] < 10**9)
        price(spec["input_rate"])
        price(spec["output_rate"])
    return int(price(config["usd_cap"]) * MICRO)


def authorize(config, phase):
    cap = validate(config)
    check(config["data_release_approved"] is True and config["spending_approved"] is True)
    check(isinstance(config["approval_ref"], str) and config["approval_ref"].strip())
    counts = config["calls_per_family"]
    check(counts[phase] > 0)
    if config["stage"] == "direct_pilot":
        check(counts["predict"] <= 101 and counts["decide"] == 0)
    elif config["stage"] == "rehearsal_pilot":
        check(counts["predict"] == 0 and counts["decide"] <= 101 * 15 and counts["decide"] % 15 == 0)
    else:
        check(config["pilot_reviewed"] is True)
    return cap


def matrix(rows, n):
    check(type(rows) is list and len(rows) == n)
    for row in rows:
        check(type(row) is list and len(row) == 64 and all(type(v) is int and v >= 0 for v in row))


def messages(packet, phase, *, allow_donor=False):
    """Fail closed on extra organizer fields before making a provider request."""
    if phase == "predict":
        check(set(packet) == {"messages"})
        system, user = packet["messages"]
        check(set(system) == set(user) == {"role", "content"})
        check(system["role"] == "system" and user["role"] == "user")
        check(type(system["content"]) is str and type(user["content"]) is str)
        body = json.loads(user["content"])
        check(set(body) == {"support", "query"} and set(body["query"]) == {"C"})
        c = body["query"]["C"]
        check(len(c) in (1, 4, 8, 16))
        matrix(c, len(c))
        prompt, text = system["content"], user["content"]
    else:
        check(phase == "decide")
        check(
            set(packet)
            == {
                "objective",
                "rules",
                "schema",
                "support",
                "trials",
                "feedback",
                "remaining",
                "available",
                "committed",
            }
        )
        check(packet["feedback"] in ("blind", "distribution", "specificity"))
        check(type(packet["objective"]) is str and type(packet["schema"]) is str)
        check(
            set(packet["rules"]) == {"all", "nearest", "marginal", "cell-poisson", "shrink", "poisson"}
        )
        check(packet["committed"] is None and packet["remaining"] == 4 - len(packet["trials"]))
        check(all(type(name) is str for name in packet["available"]))
        check(all(type(value) is str for value in packet["rules"].values()))
        for trial in packet["trials"]:
            check(
                set(trial)
                <= {
                    "probe",
                    "incumbent",
                    "mmd2",
                    "fold_mmd2",
                    "detection_mae",
                    "spread_error",
                    "query_gain",
                }
            )
            for field, value in trial.items():
                if field in ("probe", "incumbent"):
                    check(type(value) is str)
                elif field == "fold_mmd2":
                    check(
                        type(value) is list
                        and len(value) == 3
                        and all(type(x) in (int, float) for x in value)
                    )
                else:
                    check(type(value) in (int, float))
            if packet["feedback"] == "blind":
                check(set(trial) <= {"probe", "incumbent"})
            if packet["feedback"] != "specificity":
                check("query_gain" not in trial)
        body, prompt, text = packet, PROMPT, encode(packet).decode()
    support = body["support"]
    required = {"track", "anchor_block_sizes", "giver", "receiver", "output_shape", "B"}
    check(required <= set(support) <= required | {"A", "paired_anchors", "tissue"})
    check(support["output_shape"] == [8, 64] and support["anchor_block_sizes"] == [11, 11, 10])
    check(type(support.get("tissue", "")) is str)
    check(type(support.get("paired_anchors", False)) is bool)
    if support["track"] == "donor":
        # Paired preview only. The organizer verifies distinct donors and B-selected
        # columns before serialization. No donor identifiers cross this boundary.
        check(allow_donor is True and phase == "predict" and len(body["query"]["C"]) == 16)
        check("A" in support and support.get("paired_anchors") is False and support.get("tissue"))
        panel = support["receiver"]
        check(type(panel) is dict and panel == support["giver"])
        check(panel.get("species") == "Human" and panel.get("modality") == "rna")
        check(type(panel.get("assay")) is str and panel["assay"])
        for key in ("feature_names", "feature_ids"):
            check(type(panel.get(key)) is list and all(type(v) is str and v for v in panel[key]))
        check(len(set(panel["feature_ids"])) == 64)
    else:
        check(support["track"] in ("species", "modality"))
    for role in ("giver", "receiver"):
        spec = support[role]
        check(
            set(spec)
            in ({"species", "assay", "modality", "feature_names", "feature_ids"}, {"modality", "width"})
        )
        check(all(type(spec.get(key, "")) is str for key in ("modality", "species", "assay")))
        if "width" in spec:
            check(spec["width"] == 64)
        else:
            for key in ("feature_names", "feature_ids"):
                check(len(spec[key]) == 64 and all(type(v) is str for v in spec[key]))
    matrix(support["B"], 32)
    if phase == "decide" or "A" in support:
        matrix(support["A"], 32)
    return prompt, text


def request(provider, model, maximum, system, user, key):
    message = {"role": "user", "content": user}
    if provider == "openai":
        return (
            "api.openai.com",
            "/v1/responses",
            {"Authorization": "Bearer " + key},
            dict(model=model, instructions=system, input=user, max_output_tokens=maximum, store=False),
        )
    if provider == "anthropic":
        return (
            "api.anthropic.com",
            "/v1/messages",
            {"x-api-key": key, "anthropic-version": "2026-10-21"},
            dict(model=model, system=system, messages=[message], max_tokens=maximum),
        )
    check(provider == "google")
    return (
        "generativelanguage.googleapis.com",
        f"/v1beta/models/{model}:generateContent",
        {"x-goog-api-key": key},
        dict(
            systemInstruction={"parts": [{"text": system}]},
            contents=[{"role": "user", "parts": [{"text": user}]}],
            generationConfig={"maxOutputTokens": maximum},
        ),
    )


def tls_context():
    """Use the system CA bundle on macOS when Python has no trust store of its own."""
    if sys.platform == "darwin" and not {"SSL_CERT_FILE", "SSL_CERT_DIR"}.intersection(os.environ):
        paths = ssl.get_default_verify_paths()
        bundle = Path("/etc/ssl/cert.pem")
        if not paths.cafile and not paths.capath and bundle.is_file():
            return ssl.create_default_context(cafile=str(bundle))
    return ssl.create_default_context()


def post(host, path, headers, body):
    """Single attempt. Never forward credentials through redirects or print HTTP errors."""
    with closing(HTTPSConnection(host, timeout=45, context=tls_context())) as connection:
        connection.request("POST", path, encode(body), {**headers, "Content-Type": "application/json"})
        response = connection.getresponse()
        check(response.status == 200)
        raw = response.read(LIMIT + 1)
        check(len(raw) <= LIMIT)
        return json.loads(raw)


def usage(provider, reply):
    if provider == "google":
        data = reply["usageMetadata"]
        n = data["promptTokenCount"]
        m = max(
            data["totalTokenCount"] - n,
            data.get("candidatesTokenCount", 0) + data.get("thoughtsTokenCount", 0),
        )
        version = reply["modelVersion"]
    else:
        data = reply["usage"]
        n, m = data["input_tokens"], data["output_tokens"]
        if provider == "anthropic":
            n += data.get("cache_read_input_tokens", 0) + data.get("cache_creation_input_tokens", 0)
        version = reply["model"]
    check(MODEL.fullmatch(version) and positive(n) and type(m) is int and m >= 0)
    return n, m, version


def output(provider, reply, phase):
    if provider == "openai":
        check(reply["status"] == "completed")
        parts = [
            p["text"]
            for m in reply["output"]
            if m["type"] == "message"
            for p in m["content"]
            if p["type"] == "output_text"
        ]
    elif provider == "anthropic":
        check(reply["stop_reason"] == "end_turn")
        parts = [p["text"] for p in reply["content"] if p["type"] == "text"]
    else:
        (candidate,) = reply["candidates"]
        check(candidate["finishReason"] == "STOP")
        parts = [p["text"] for p in candidate["content"]["parts"] if not p.get("thought")]
    result = json.loads("".join(parts))
    if phase == "predict":
        matrix(result, 8)
    else:
        check(type(result) is dict and set(result) in ({"probe"}, {"probe", "incumbent"}, {"commit"}))
    return encode(result)


SCHEMA = """CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY, started TEXT DEFAULT CURRENT_TIMESTAMP, config_hash TEXT, request_hash TEXT,
    provider TEXT, phase TEXT, model TEXT, version TEXT, status TEXT, elapsed_ms INTEGER,
    input_tokens INTEGER, output_tokens INTEGER, reserved_micro INTEGER, charge_micro INTEGER
)"""


def fingerprint(config):
    return sha256(Path(__file__).read_bytes() + encode(config)).hexdigest()


def reserve(db, config, provider, phase, cap, packet, credentials):
    """Atomic accounting across processes. The reservation survives abrupt client termination."""
    budget = ceiling(config, provider, phase)
    key = fingerprint(config)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(SCHEMA)
        count, spent, blocked = db.execute(
            """
            SELECT count(*) FILTER (WHERE provider=? AND phase=?),
                   coalesce(sum(charge_micro),0),
                   count(*) FILTER (WHERE config_hash!=? OR status IN ('overrun','unknown','reserved'))
            FROM calls""",
            (provider, phase, key),
        ).fetchone()
        check(not blocked and count < config["calls_per_family"][phase] and spent + budget <= cap)
        token = credentials[KEYS[provider]]
        check(token.strip())
        row = db.execute(
            """
            INSERT INTO calls (config_hash, request_hash, provider, phase, model, status,
                               reserved_micro, charge_micro)
            VALUES (?, ?, ?, ?, ?, 'reserved', ?, ?)""",
            (
                key,
                sha256(encode(packet)).hexdigest(),
                provider,
                phase,
                config["models"][provider]["model"],
                budget,
                budget,
            ),
        ).lastrowid
        return row, token


def invoke(path, provider, phase, packet, *, live=False, transport=post, credentials=None):
    check(live is True and path.is_absolute() and provider in KEYS)
    check(not path.is_symlink() and path.parent.stat().st_mode & 0o077 == 0)
    config = json.loads(path.read_bytes())
    cap = authorize(config, phase)
    system, user = messages(packet, phase)
    spec = config["models"][provider]
    maximum = config["output_limits"][phase]
    params = request(provider, spec["model"], maximum, system, user, "")
    # Operator-supplied full input bound, plus a conservative local check for oversized packets.
    check(len(encode(params[-1])) <= spec["input_bound"])
    with closing(sqlite3.connect(path.with_name("ledger.sqlite3"))) as db:
        credentials = os.environ if credentials is None else credentials
        row, key = reserve(db, config, provider, phase, cap, packet, credentials)
        start = monotonic()
        n = m = version = None
        status, charge = "unknown", ceiling(config, provider, phase)
        try:
            reply = transport(*request(provider, spec["model"], maximum, system, user, key))
            n, m, version = usage(provider, reply)
            charge = cost(spec, n, m)
            if n > spec["input_bound"] or m > maximum + spec["extra_output_bound"]:
                status = "overrun"
                raise ValueError("Reviewed token bound exceeded")
            status = "invalid"
            result = output(provider, reply, phase)
            status = "ok"
            return result
        finally:
            with db:
                db.execute(
                    """UPDATE calls SET version=?,status=?,elapsed_ms=?,input_tokens=?,
                            output_tokens=?,charge_micro=? WHERE id=?""",
                    (version, status, round(1000 * (monotonic() - start)), n, m, charge, row),
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--phase", choices=("predict", "decide"), required=True)
    parser.add_argument("--provider", choices=KEYS, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    raw = sys.stdin.buffer.read(LIMIT + 1)
    check(len(raw) <= LIMIT)
    sys.stdout.buffer.write(
        invoke(args.config, args.provider, args.phase, json.loads(raw), live=args.live)
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Gateway blocked or failed. Check local approvals and usage ledger.")
