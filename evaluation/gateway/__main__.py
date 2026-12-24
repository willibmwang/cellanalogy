"""Size direct and rehearsal scenarios without credentials, model requests or ledger writes."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from ..protocol import assignments, direction
from .adapter import KEYS, LIMIT, MICRO, ceiling, check, encode, fingerprint, messages, request, validate


def sizes(root):
    card = json.loads((root / "manifest.json").read_bytes())
    path = root / "episodes.jsonl"
    with path.open("rb") as f:
        check(sha256(f.read()).hexdigest() == card["files"][path.name])
    # These suites require only source metadata and episode assignments.
    reader = SimpleNamespace(sources=card["sources"])
    with path.open() as stream:
        tasks = list(map(json.loads, stream))

    def directions(suite):
        return Counter(direction(case.matched) for case in assignments(tasks, reader, suite))

    pilot, balanced, human = map(directions, ("pilot", "balanced", "human"))
    return dict(
        release=card["version"],
        directions=len(pilot),
        human_directions=len(human),
        pilot=sum(pilot.values()),
        balanced=sum(balanced.values()),
        human=sum(human.values()),
        full=len(tasks),
        human_pilot=sum(pilot[d] for d in human),
    )


def check_packets(root, counts, config=None):
    """Exercise both interfaces with local scripted choices. Return aggregate counts and sizes only."""
    from alpha.episodes import SEED
    from alpha.export import Reader
    from ..protocol import Episode
    from ..rehearsal.practice import decide, play
    from ..rehearsal.v2 import schedule
    from ..runner import frozen_prefix, snapshot

    reader = Reader(root)
    snapshot(reader)
    result = {phase: dict(checked=0, max_packet_bytes=0) for phase in ("predict", "decide")}

    def inspect(phase, packet):
        raw = encode(packet)
        check(len(raw) <= LIMIT)
        system, user = messages(json.loads(raw), phase)
        if config:
            for provider, spec in config["models"].items():
                body = request(
                    provider, spec["model"], config["output_limits"][phase], system, user, ""
                )[-1]
                check(len(encode(body)) <= spec["input_bound"])
        stats = result[phase]
        stats["checked"] += 1
        stats["max_packet_bytes"] = max(stats["max_packet_bytes"], len(raw))

    for case in assignments(reader.tasks(), reader, "pilot"):
        episode = Episode(reader, case)
        state = json.loads(encode(frozen_prefix(episode.support())))
        text = json.dumps(
            dict(support=state["support"], query={"C": episode.query()["C"]}), separators=(",", ":")
        )
        inspect(
            "predict",
            dict(
                messages=[dict(role="system", content=state["system"]), dict(role="user", content=text)]
            ),
        )

    def script(view):
        inspect("decide", view)
        return decide(view)

    if counts["human_pilot"]:
        cfg = dict(per_direction=1, paired=False, animal_to_human_only=True)
        for (episode,) in schedule(reader, cfg):
            play(episode.support(), SEED, script)
    check(result["predict"]["checked"] == counts["pilot"])
    check(result["decide"]["checked"] == counts["human_pilot"] * 15)
    return result


def ledger(path, config):
    """Read only after collection has finished. Do not extrapolate unknown usage as zero."""
    if not path.exists() or not path.stat().st_size:
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        check(
            not db.execute(
                "SELECT count(*) FROM calls WHERE config_hash!=?", (fingerprint(config),)
            ).fetchone()[0]
        )
        return [
            dict(r)
            for r in db.execute(
                """
            SELECT provider,phase,model,version,status,count(*) AS calls,
                   sum(input_tokens) AS input_tokens,sum(output_tokens) AS output_tokens,
                   sum(charge_micro) AS charged_or_reserved_micro_usd
            FROM calls GROUP BY provider,phase,model,version,status
            ORDER BY provider,phase,version,status"""
            )
        ]


def scenarios(counts, config=None, records=()):
    cap = validate(config) if config else None

    def quote(n, phase):
        calls = n * (15 if phase == "decide" else 1)
        row = dict(calls_per_family=calls, calls=calls * len(KEYS))
        if config:
            bound = calls * sum(ceiling(config, k, phase) for k in KEYS)
            row.update(upper_usd=bound / MICRO, within_fresh_cap=bound <= cap)
            amounts = Counter()
            totals = Counter()
            for r in records:
                if r["phase"] == phase:
                    amounts[r["provider"]] += r["charged_or_reserved_micro_usd"]
                    totals[r["provider"]] += r["calls"]
            if all(totals[k] for k in KEYS):
                row["projected_usd_from_logged_attempts"] = round(
                    sum(amounts[k] / totals[k] for k in KEYS) * calls / MICRO, 6
                )
        return row

    rows = {name: quote(counts[name], "predict") for name in ("pilot", "balanced", "human", "full")}
    rows["human_rehearsal_one_seed"] = quote(counts["human_pilot"], "decide")
    rows["pilot_rehearsal_one_seed"] = quote(counts["pilot"], "decide")
    rows["balanced_rehearsal_three_seeds"] = quote(counts["balanced"] * 3, "decide")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("../datasets/combined"))
    parser.add_argument(
        "--config", type=Path, help="Private rate card and cap; approval flags may stay false"
    )
    parser.add_argument(
        "--check-packets",
        action="store_true",
        help="Validate measured direct inputs and scripted animal-to-human rehearsal locally",
    )
    args = parser.parse_args()
    counts = sizes(args.root)
    config, history = None, []
    if args.config:
        config = json.loads(args.config.read_bytes())
        validate(config)
        history = ledger(args.config.with_name("ledger.sqlite3"), config)
    report = dict(
        offline=True,
        counts=counts,
        families=list(KEYS),
        ledger=history,
        scenarios=scenarios(counts, config, history),
    )
    if args.check_packets:
        try:
            report["packets"] = check_packets(args.root, counts, config)
        except Exception:
            parser.error(
                "Local packet check failed. Check the release, dependencies, schemas and input bounds."
            )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
