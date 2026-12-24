"""Secondary development audit. Lock one rule before two different C queries on identical A/B."""

import argparse
from collections import defaultdict
from pathlib import Path
import json

import numpy as np
import pandas as pd

from alpha.episodes import SEED
from alpha.export import Reader
from ..protocol import digest, direction, Case, Episode
from ..targets import eligible_pairs
from ..metrics import energy
from ..scoring import win
from ..runner import snapshot
from .environment import fit, blocks, draw
from .study import play


def target_score(x, y, a, b):
    """Keep the original energy control reproducible after the main metric change."""
    gain = ((energy(x, b) - energy(x, a)) + (energy(y, a) - energy(y, b))) / 2
    return dict(target_win=win(gain), tied=float(win(gain) == 0.5))


def paired_sample(reader):
    # Choose one eligible family per direction without looking at any target scores.
    groups = defaultdict(dict)
    for key, pairs in eligible_pairs(reader.tasks(), reader.data.obs.donor.tolist()):
        groups[key[0]][digest([SEED, key])] = pairs
    for name, by_key in sorted(groups.items()):
        yield from by_key[min(by_key)]


def choices(history):
    """Ablation after the main pilot. The restricted arm excludes all C-blind decisions."""
    nearest = [r for r in history if r["probe"].endswith("/nearest")]
    return {
        "fixed-pooled": history[0]["probe"],
        "fixed-nearest": nearest[0]["probe"],
        "rehearsed": min(history, key=lambda r: r["loss"])["probe"],
        "rehearsed-nearest": min(nearest, key=lambda r: r["loss"])["probe"],
    }


def collect_pairs(path, reader, seeds):
    # Commit for all paired supports before constructing any C/D values.
    plans = []
    for first, second in paired_sample(reader):
        one = Episode(reader, Case(first, first)).support()
        two = Episode(reader, Case(second, second)).support()
        if digest(one) != digest(two):
            raise ValueError("Different support")
        for seed in seeds:
            trial = play(one, 8, seed)
            actions = choices(trial["history"])
            if actions["rehearsed"] != trial["committed"]:
                raise ValueError("Unexpected commitment")
            plans.append(
                dict(
                    first=first["id"],
                    second=second["id"],
                    seed=seed,
                    choices=actions,
                    support_sha256=digest(one),
                )
            )
    with (path / "paired_choices.json").open("x") as stream:
        json.dump(plans, stream)
    return plans


def grade_pairs(reader, plans):
    tasks = {t["id"]: t for t in reader.tasks()}
    for plan in plans:
        first, second = tasks[plan["first"]], tasks[plan["second"]]
        left, right = [Episode(reader, Case(t, t)) for t in (first, second)]
        support = left.support()
        if digest(support) != plan["support_sha256"] or digest(right.support()) != digest(support):
            raise ValueError("Changed support")
        state = fit(blocks(support))
        ca, cb = left.query()["C"], right.query()["C"]
        da, db = left.reference(), right.reference()
        for method, action in plan["choices"].items():
            points = []
            for k in range(5):
                seed = plan["seed"] + 10000 + k
                a, b = draw(state, action, ca, seed), draw(state, action, cb, seed)
                points.append(target_score(a, b, da, db))
            yield dict(
                model=method,
                direction=direction(first),
                donor=reader.data.obs.donor.iat[first["B"][0]],
                seed=plan["seed"],
                query_blind=float(action.endswith("/all")),
                tied=np.mean([r["tied"] for r in points]),
                target_win=np.mean([r["target_win"] for r in points]),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    path = parser.parse_args().path
    reader = Reader()
    release = snapshot(reader)
    path.mkdir(mode=0o700, parents=True)
    seeds = (SEED, SEED + 50000, SEED + 100000)
    plans = collect_pairs(path, reader, seeds)
    frame = pd.DataFrame(grade_pairs(reader, plans))
    scores = ["target_win", "tied", "query_blind"]
    keys = ["model", "direction"]
    grouped = frame.groupby(keys + ["donor"])[scores].mean().groupby(level=keys).mean()
    counts = (
        frame[frame.seed == seeds[0]]
        .groupby(keys)
        .agg(pairs=("seed", "size"), donors=("donor", "nunique"))
    )
    report = counts.join(grouped)
    report.to_csv(path / "paired.csv", float_format="%.9g")
    print(release["release"], len(plans) // len(seeds), "pairs", frame.direction.nunique(), "directions")
    print(report.groupby(level="model")[scores].mean().to_string())


if __name__ == "__main__":
    main()
