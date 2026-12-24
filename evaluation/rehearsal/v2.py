"""Compare three four-probe histories on identical support. Collect before private MMD² grading."""

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from time import monotonic

from alpha.build import checksum
from alpha.episodes import MIN_DONORS, SEED
from alpha.export import Reader
from ..protocol import Case, Episode, digest, direction, encode
from ..runner import AdapterError, call, snapshot, source_hashes
from .practice import BUDGET, CONDITIONS, QUERY_WEIGHT, decide, play
from .study import sample
from .target_audit import paired_sample

SEEDS = (SEED, SEED + 50000, SEED + 100000)
VERSION = "mmd-rehearsal-v2"


def stratum(reader, task):
    if task["track"] == "modality":
        return "modality"
    if (
        reader.sources[task["giver"]]["species"] != "Human"
        and reader.sources[task["receiver"]]["species"] == "Human"
    ):
        return "animal-human"
    return "other-species"


def schedule(reader, cfg):
    def include(t):
        return not cfg.get("animal_to_human_only") or stratum(reader, t) == "animal-human"

    cases = [case for case in sample(reader, cfg["per_direction"]) if include(case.matched)]
    donors = reader.data.obs.donor.tolist()
    template_donors = defaultdict(set)
    for case in cases:
        t = case.matched
        for role in "AB":
            template_donors[direction(t), tuple(t["anchors"]), t["target"], role].add(donors[t[role][0]])
    if not cases or any(len(v) < MIN_DONORS for v in template_donors.values()):
        raise ValueError("Insufficient donor replication for at least one selected template")
    for case in cases:
        yield [Episode(reader, case)]
    if cfg["paired"]:
        for pair in paired_sample(reader):
            if include(pair[0]):
                yield [Episode(reader, Case(t, t)) for t in pair]


def identity(episodes):
    support = episodes[0].support()
    if any(ep.support() != support for ep in episodes[1:]):
        raise ValueError("Different A/B for paired queries")
    return support, dict(
        tasks=[ep.case.matched["id"] for ep in episodes], support_sha256=digest(support)
    )


def collect(
    path,
    per_direction=8,
    seeds=SEEDS,
    paired=True,
    adapter=None,
    timeout=60,
    root=None,
    animal_to_human_only=False,
):
    if adapter is not None and not adapter:
        raise ValueError("Expected an adapter executable")
    if not 1 <= per_direction <= 512 or timeout <= 0:
        raise ValueError("Invalid template count or timeout")
    if not seeds or len(set(seeds)) != len(seeds) or min(seeds) < 0:
        raise ValueError("Supply distinct nonnegative seeds")
    reader = Reader(root) if root else Reader()
    cfg = dict(
        **snapshot(reader),
        version=VERSION,
        conditions=list(CONDITIONS),
        budget=BUDGET,
        query_weight=QUERY_WEIGHT,
        per_direction=per_direction,
        seeds=list(seeds),
        paired=paired,
        animal_to_human_only=animal_to_human_only,
        policy=digest(adapter) if adapter else "scripted",
        code={
            **source_hashes(),
            **{"rehearsal/" + p.name: checksum(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
        },
    )
    path.mkdir(mode=0o700, parents=True)
    log = path / "choices.jsonl.gz"
    started = monotonic()
    count = pairs = calls = failures = 0

    def external(view):
        nonlocal calls
        calls += 1
        return call(adapter, "decide", view, timeout)

    with gzip.open(log, "xt", compresslevel=1) as stream:
        for episodes in schedule(reader, cfg):
            support, key = identity(episodes)
            for seed in seeds:
                row = dict(key, seed=seed)
                try:
                    row["runs"] = play(support, seed, external if adapter else decide)
                except (AdapterError, ValueError) as exc:
                    if not adapter:
                        raise
                    row["error"] = str(exc)
                    failures += 1
                stream.write(encode(row).decode() + "\n")
                if failures:
                    break
            # Once a matched trajectory fails the study is ungradable. Avoid further calls.
            if failures:
                break
            count += 1
            pairs += int(len(episodes) == 2)
            if count % 100 == 0:
                print(f"{count} supports committed in {monotonic() - started:.1f}s", flush=True)
    cfg.update(
        choices_sha256=checksum(log),
        supports=count,
        pairs=pairs,
        adapter_calls=calls,
        failures=failures,
        seconds=monotonic() - started,
    )
    (path / "rehearsal.json").write_text(json.dumps(cfg, indent=2) + "\n")
    if failures:
        raise AdapterError("Incomplete trajectory. See the private run log.")
    print(f"{count - pairs} single tasks, {pairs} paired supports, {failures} failed trajectories")
    return cfg


def verified(reader, path, cfg):
    log = path / "choices.jsonl.gz"
    if (
        cfg["version"] != VERSION
        or cfg["conditions"] != list(CONDITIONS)
        or cfg["budget"] != BUDGET
        or cfg["query_weight"] != QUERY_WEIGHT
        or cfg["failures"]
        or snapshot(reader)["manifest_sha256"] != cfg["manifest_sha256"]
        or checksum(log) != cfg["choices_sha256"]
    ):
        raise ValueError("Incomplete study or changed release, configuration or choices")
    with gzip.open(log, "rt") as stream:
        count = 0
        for episodes in schedule(reader, cfg):
            support, key = identity(episodes)
            for seed in cfg["seeds"]:
                line = stream.readline()
                if not line:
                    raise ValueError("Missing trajectory")
                row = json.loads(line)
                histories = row.pop("runs")
                if row != dict(key, seed=seed) or set(histories) != set(CONDITIONS):
                    raise ValueError("Episode or arm mismatch")
                yield episodes, support, seed, histories
            count += 1
        if stream.readline() or count != cfg["supports"]:
            raise ValueError("Wrong number of supports")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="phase", required=True)
    p = commands.add_parser("collect")
    p.add_argument("path", type=Path)
    p.add_argument("--per-direction", type=int, default=8)
    p.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    p.add_argument("--no-pairs", dest="paired", action="store_false")
    p.add_argument("--animal-to-human-only", action="store_true")
    p.add_argument("--timeout", type=int, default=60)
    p.add_argument("--root", type=Path)
    p.add_argument("--adapter", nargs=argparse.REMAINDER)
    grade = commands.add_parser("score")
    grade.add_argument("path", type=Path)
    grade.add_argument("--root", type=Path)
    args = vars(parser.parse_args())
    if args.pop("phase") == "collect":
        if args["adapter"] == []:
            parser.error("--adapter requires an executable")
        collect(**args)
    else:
        from .v2_score import score

        score(**args)


if __name__ == "__main__":
    main()
