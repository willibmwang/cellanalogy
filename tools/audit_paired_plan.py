"""Offline design check using alpha-003 development controls only. No leaderboard changes."""

from collections import defaultdict
from pathlib import Path
import json
import random

import numpy as np
import pandas as pd

from alpha.coverage import donor_key
from alpha.episodes import MIN_DONORS, SEED
from alpha.export import Reader
from evaluation.calibration import pools
from evaluation.mmd import bandwidth, mmd2, real_redraws
from evaluation.protocol import Case, Episode, assignments, digest, direction
from evaluation.rehearsal.target_audit import paired_sample
from evaluation.runner import snapshot
from evaluation.worker import predict

EPS = 1e-12
REPEATS = 100


def criteria(xx, xy, yx, yy, bx, by):
    """Rows are forecasts X and Y. Columns are their two possible references."""
    matched = (xy + yx - xx - yy) / 2 > EPS
    beats = (bx - xx > EPS) & (by - yy > EPS)
    # Reverse the two forecasts while leaving the hidden targets and B fixed.
    reverse = ((xx + yy - xy - yx) / 2 > EPS) & (bx - yx > EPS) & (by - xy > EPS)
    return dict(
        match=np.mean(matched),
        both=np.mean(beats),
        passed=np.mean(matched & beats),
        reversed=np.mean(reverse),
    )


def draw_losses(pool, first, second, sigma, key):
    # Reuse the same sample for both comparisons. Never sample a cell twice inside a set.
    rng = random.Random(digest([SEED, key]))
    ids = np.array([rng.sample(range(len(pool)), 8) for _ in range(REPEATS)])
    return tuple(real_redraws(pool, d, ids, sigma) for d in (first, second))


def sufficient(pairs, donors):
    return all(len({donors[a[k][0]] for a, _ in pairs}) >= MIN_DONORS for k in "AB")


def rotate(pairs, reciprocal, donors):
    """One alternate human per unique receiver panel, from the reciprocal RNA tasks."""
    blocks = {}
    for a, b in pairs:
        old = blocks.setdefault(tuple(a["B"]), (a, b))
        if any(t["D"] != u["D"] for t, u in zip(old, (a, b))):
            raise ValueError("Repeated receiver anchors must have the same hidden references")
    order = sorted(blocks, key=lambda tag: digest([SEED, list(tag)]))
    if len({donors[k[0]] for k in order}) != len(order) or len(order) < MIN_DONORS:
        raise ValueError("Rotation requires a distinct donor for each block")
    result = {}
    for key, other in zip(order, order[1:] + order[:1]):
        queries = []
        for t, g in zip(blocks[key], blocks[other]):
            if t["target"] != g["target"] or t["receiver"] != g["receiver"]:
                raise ValueError("Mismatched target or study")
            (rows,) = reciprocal[g["receiver"], g["giver"], other, g["target"]]
            if len(rows) != 16 or any(donors[i] != donors[other[0]] for i in rows):
                raise ValueError("Invalid reciprocal query")
            queries.append(list(rows))
        result[key] = queries
    return result


def audit(reader):
    manifest = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
    card = json.loads(manifest.read_bytes())
    if snapshot(reader)["manifest_sha256"] != digest(card):
        raise ValueError("Use the pinned alpha-003 development release")
    tasks = list(reader.tasks())
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    spare = pools(reader, tasks)
    seen = {digest(Episode(reader, c).support()) for c in assignments(tasks, reader, "pilot")}
    reciprocal = defaultdict(set)
    for t in tasks:
        reciprocal[t["giver"], t["receiver"], tuple(t["A"]), t["target"]].add(tuple(t["C"]))

    groups = defaultdict(list)
    for a, b in paired_sample(reader):
        if a["track"] == "modality":
            arm = "cross-assay"
        elif reader.sources[a["receiver"]]["species"] == "Human":
            arm = "animal-to-human"
        else:
            continue
        groups[arm, direction(a)].append((a, b))

    for (arm, domain), pairs in groups.items():
        if not sufficient(pairs, donors):
            raise ValueError("Fewer than three donors on a side")
        with_spares = [
            pair for pair in pairs if all(len(spare[t["D"][0]]) >= 8 for t in pair)
        ]
        usable = {a["id"] for a, b in with_spares} if sufficient(with_spares, donors) else set()
        alternate = rotate(pairs, reciprocal, donors) if arm == "animal-to-human" else {}

        for a, b in pairs:
            left, right = [Episode(reader, Case(t, t)) for t in (a, b)]
            sup = left.support()
            key = digest(sup)
            if key in seen or key != digest(right.support()) or a["target"] == b["target"]:
                raise ValueError("Expected two targets on one new support")
            seen.add(key)
            dx, dy = left.reference(), right.reference()
            B = np.asarray(sup["B"])
            sigma = bandwidth(B)
            baseline = predict(sup, "resample-b", SEED)
            bx, by = [mmd2(baseline, d, sigma) for d in (dx, dy)]
            info = dict(arm=arm, direction=domain, donor=donors[a["B"][0]],
                        eligible=a["id"] in usable)

            def fixed(name, x, y):
                distances = [mmd2(z, d, sigma) for z in (x, y) for d in (dx, dy)]
                return dict(info, control=name, **criteria(*distances, bx, by))

            def repeated(name, x, y):
                first = draw_losses(x, dx, dy, sigma, [key, name, 1])
                second = draw_losses(y, dx, dy, sigma, [key, name, 2])
                return dict(info, control=name, **criteria(*first, *second, bx, by))

            yield fixed("Resample B", baseline, baseline)
            yield repeated("Independent B draws", B, B)
            forecasts = [
                predict({**sup, **ep.query()}, "poisson-abc", SEED) for ep in (left, right)
            ]
            yield fixed("Poisson ABC", *forecasts)

            def panel(rows):
                if any(obs.partition.iat[i] != "context" for i in rows):
                    raise ValueError("A control pool includes a hidden row")
                return left.y[rows][:, left.dest_cols].toarray()

            if info["eligible"]:
                yield repeated("Real targets", panel(spare[a["D"][0]]), panel(spare[b["D"][0]]))
            context = alternate.pop(tuple(a["B"]), None)
            if context:
                row = repeated("Copy C", panel(context[0]), panel(context[1]))
                yield dict(row, arm="human-to-human")


def report(rows):
    frame = pd.DataFrame(rows)
    keys = ["arm", "control", "direction", "donor"]
    cols = ["match", "both", "passed", "reversed"]
    counts = frame.groupby(keys[:2]).agg(
        pairs=("passed", "size"), directions=("direction", "nunique"), with_spares=("eligible", "sum")
    )
    per_donor = frame.groupby(keys)[cols].mean()
    per_direction = per_donor.groupby(level=keys[:3]).mean()
    return counts.join(100 * per_direction.groupby(level=keys[:2]).mean())


if __name__ == "__main__":
    data = list(audit(Reader()))
    board = report(data)
    shortcut = (
        0.25 * board.loc[("human-to-human", "Copy C"), "passed"]
        + 0.50 * board.loc[("animal-to-human", "Independent B draws"), "passed"]
        + 0.25 * board.loc[("cross-assay", "Independent B draws"), "passed"]
    )
    print(f"Weighted Copy C / independent B strategy: {shortcut:.2f}%")
    for title, subset in [
        ("All available pairs per control", data),
        ("Restricted to pairs eligible for the real-cell control", [r for r in data if r["eligible"]]),
    ]:
        print(title)
        print(report(subset).to_string(float_format=lambda v: f"{v:.2f}"))
