"""Private evaluation of committed v2 rules. No feedback or action selection occurs here."""

import json

import numpy as np
import pandas as pd

from alpha.coverage import donor_key
from alpha.episodes import MIN_DONORS
from alpha.export import Reader
from ..mmd import bandwidth, mmd2
from ..protocol import direction
from ..worker import predict
from .environment import blocks, draw, fit
from .practice import CONDITIONS, checkpoints
from .v2 import stratum, verified
from .uncertainty import intervals

FIXED = "marginal/nearest"
EPS = 1e-12


def contrast(x, y, a, b, sigma):
    """Score the intended vs exchanged references on a common B-only kernel."""
    correct = (mmd2(x, a, sigma) + mmd2(y, b, sigma)) / 2
    swapped = (mmd2(x, b, sigma) + mmd2(y, a, sigma)) / 2
    gain = swapped - correct
    tied = abs(gain) <= EPS
    return correct, gain, 0.5 if tied else float(gain > 0), float(tied)


def paired(episodes, state, sigma, seeds, choices):
    (ca, cb), (a, b) = [ep.query()["C"] for ep in episodes], [ep.reference() for ep in episodes]
    scores = {}
    for action in sorted({FIXED, *choices.values()}):
        values = [
            contrast(draw(state, action, ca, s), draw(state, action, cb, s), a, b, sigma) for s in seeds
        ]
        scores[action] = np.mean(values, axis=0)
    for (mode, k), action in {**choices, ("fixed-nearest", 0): FIXED}.items():
        loss, gain, win, tied = scores[action]
        yield dict(
            mode=mode,
            probes=k,
            choice=action,
            ignore_c=float(action.endswith("/all")),
            mmd2=loss,
            query_gain=gain,
            query_win=win,
            query_tied=tied,
        )


def single(episode, support, state, sigma, seeds, choices, histories):
    query, ref = episode.query()["C"], episode.reference()
    actions = {t["probe"] for row in histories.values() for t in row["history"]}
    losses = {
        action: float(np.mean([mmd2(draw(state, action, query, s), ref, sigma) for s in seeds]))
        for action in sorted(actions | {FIXED})
    }
    copy = np.mean([mmd2(predict(support, "resample-b", s), ref, sigma) for s in seeds])
    for (mode, k), action in choices.items():
        trials = histories[mode]["history"][:k]
        picked = next(t for t in trials if t["probe"] == action)
        loss = losses[action]
        delta = losses[choices[mode, 1]] - loss
        yield dict(
            mode=mode,
            probes=k,
            choice=action,
            ignore_c=float(action.endswith("/all")),
            mmd2=loss,
            practice_mmd2=picked.get("mmd2", np.nan),
            practice_query_gain=picked.get("query_gain", np.nan),
            vs_first=delta,
            vs_blind=losses[choices["blind", k]] - loss,
            vs_distribution=losses[choices["distribution", k]] - loss,
            vs_copy=copy - loss,
            vs_nearest=losses[FIXED] - loss,
            vs_uniform=np.mean([losses[t["probe"]] for t in trials]) - loss,
            improved=float(delta > EPS),
            regressed=float(delta < -EPS),
            switched=float(choices[mode, 2 if k == 4 else 1] != action),
        )


def grade(episodes, support, seed, histories):
    # Freeze every checkpoint and fit with support only, before accessing either C or D.
    choices = {
        (mode, k): action for mode in CONDITIONS for k, action in checkpoints(histories[mode]).items()
    }
    state = fit(blocks(support))
    sigma = bandwidth(support["B"])
    seeds = range(seed + 10000, seed + 10005)
    if len(episodes) == 2:
        yield from paired(episodes, state, sigma, seeds, choices)
    else:
        yield from single(episodes[0], support, state, sigma, seeds, choices, histories)


def summarize(frame):
    ids = ["mode", "probes", "seed", "direction", "donor", "target"]
    within = frame.groupby(ids).mean(numeric_only=True)
    donors = within.groupby(level=ids[:-1]).mean()
    directions = donors.groupby(level=ids[:-2]).mean()
    counts = frame.groupby(ids[:-2]).agg(
        tasks=("task", "size"), donors=("donor", "nunique"), raw_ignore_c=("ignore_c", "sum")
    )
    if counts.donors.min() < MIN_DONORS:
        raise ValueError("Fewer than three receiver donors in a direction")
    macro = directions.groupby(level=ids[:3]).mean()
    totals = counts[["tasks", "raw_ignore_c"]].groupby(level=ids[:3]).sum()
    return counts.join(directions), totals.join(macro)


def score(path, root=None):
    cfg = json.loads((path / "rehearsal.json").read_text())
    reader = Reader(root) if root else Reader()
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    codes = {key: i for i, key in enumerate(sorted(set(donors)))}
    records = {"single": [], "paired": []}
    for episodes, support, seed, histories in verified(reader, path, cfg):
        t = episodes[0].case.matched
        cohort = "single" if len(episodes) == 1 else "paired"
        for row in grade(episodes, support, seed, histories):
            records[cohort].append(
                dict(
                    task=t["id"],
                    target=t["target"],
                    donor=codes[donors[t["B"][0]]],
                    direction=direction(t),
                    stratum=stratum(reader, t),
                    seed=seed,
                    **row,
                )
            )
    for name, rows in records.items():
        if not rows:
            continue
        frame = pd.DataFrame(rows)
        directions, curve = summarize(frame)
        strata = pd.concat(
            {label: summarize(group)[1] for label, group in frame.groupby("stratum")},
            names=["stratum"],
        )
        strata.to_csv(path / f"{name}_strata.csv", float_format="%.9g")
        intervals(frame, paired=name == "paired").to_csv(
            path / f"{name}_intervals.csv", index=False, float_format="%.9g"
        )
        frame.to_csv(path / f"{name}_private.csv.gz", index=False)
        directions.to_csv(path / f"{name}_directions.csv", float_format="%.9g")
        curve.to_csv(path / f"{name}_curve.csv", float_format="%.9g")
        print(name, frame.direction.nunique(), "directions,", frame.donor.nunique(), "receiver donors")
        print(curve.groupby(level=["mode", "probes"]).mean().to_string())
