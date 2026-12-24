"""Join verified score ledgers, rank every task and test the separate real-cell margin."""

import argparse
from pathlib import Path
import json

import numpy as np
import pandas as pd

from alpha.build import checksum
from alpha.episodes import MIN_DONORS, SEED
from .protocol import digest, release_id

VALIDITY = 0.95
MIN_INFERENCE = 6
BOOTSTRAPS = 10000
KEYS = ["model", "family", "direction"]
COLUMNS = [
    "valid",
    "mmd2",
    "mmd2_u",
    "energy",
    "win_vs_copy",
    "win_vs_poisson_b",
    "copied_b_fraction",
    "unique_fraction",
    "zero_fraction",
    "detection_mae",
    "spread_error",
    "depth_error",
    "pooled_rmse",
]


def read_scores(paths):
    frames = []
    seen = set()
    setting = None
    for p in paths:
        card = json.loads((p / "grading.json").read_text())
        scores = p / "scores.csv.gz"
        if card.get("protocol") != "mmd-v1" or checksum(scores) != card["scores_sha256"]:
            raise ValueError("Unverified scores or incompatible grader")
        original = json.loads((p / "run.json").read_text())
        if not all(
            original[key] == card[key]
            for key in ("config", "manifest_sha256", "models", "predictions_sha256", "episodes")
        ):
            raise ValueError("Run and grading metadata differ")
        conf = {k: v for k, v in card["config"].items() if k != "seed"}
        if conf["suite"] == "donor":
            raise ValueError("Report donor swaps separately")
        frame = pd.read_csv(scores)
        ids = sorted(frame.task.unique())
        key = digest([release_id(card), conf, ids])
        if setting and key != setting:
            raise ValueError("Different release, conditions or assignments")
        setting = key
        if set(frame.model) != set(card["models"]) or len(ids) != card["episodes"]:
            raise ValueError("Incomplete score log")
        for model, g in frame.groupby("model"):
            pair = (model, card["predictions_sha256"])
            if pair in seen or sorted(g.task) != ids:
                raise ValueError("Repeated run or incomplete assignment")
            seen.add(pair)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def block_means(frame, cols):
    return frame.groupby(KEYS + ["donor", "target"])[cols].mean().groupby(level=KEYS + ["donor"]).mean()


def task_means(frame):
    keys = KEYS + ["tissue", "template", "task", "giver_donor", "donor", "target"]
    cols = COLUMNS + ["real_mmd2", "mmd2_on_real_subset", "margin_delta", "real_draws"]
    a = frame.groupby(keys)[cols].mean().reset_index()
    a["rank"] = a.groupby("task").mmd2.rank()
    a["worst_case"] = a.valid * a.mmd2.fillna(0) + (1 - a.valid) * 2
    shared = a.groupby("task").valid.transform("min") == 1
    a["complete_case"] = a.mmd2.where(shared)
    return a


def endpoints(a):
    cols = COLUMNS + ["worst_case", "complete_case"]
    rates = a.groupby(KEYS).agg(
        tasks=("task", "size"),
        donors=("donor", "nunique"),
        coverage=("valid", "mean"),
        scored=("mmd2", "count"),
    )
    donor = block_means(a, cols)
    per_direction = rates.join(donor.groupby(level=KEYS).mean()).reset_index()
    group = []
    for keys in [["model", "family"], ["model"]]:
        f = per_direction.groupby(keys)
        report = (
            f[cols]
            .mean()
            .join(
                f.agg(
                    tasks=("tasks", "sum"),
                    scored=("scored", "sum"),
                    directions=("direction", "size"),
                    min_coverage=("coverage", "min"),
                )
            )
        )
        report["qualified"] = report.min_coverage >= VALIDITY
        if len(keys) > 1:
            report["rank"] = report.mmd2.where(report.qualified).groupby(level="family").rank()
        else:
            report["rank"] = report.mmd2.where(report.qualified).rank()
        group.append(report.reset_index())
    return per_direction, *group


def interval(values, key, comparisons):
    x = np.asarray(values, dtype=float)
    if not len(x):
        return {}
    output = dict(delta=x.mean(), donors=len(x))
    if len(x) > 1:
        loo = (x.sum() - x) / (len(x) - 1)
        output.update(loo_min=loo.min(), loo_max=loo.max())
    if len(x) < MIN_INFERENCE:
        return dict(**output, decision="descriptive")
    rng = np.random.default_rng(int(digest([SEED, key])[:16], 16))
    draws = rng.choice(x, (BOOTSTRAPS, len(x))).mean(axis=1)
    q = 0.05 / max(comparisons, 1)
    hi = np.quantile(draws, 1 - q)
    return dict(
        **output,
        upper95=np.quantile(draws, 0.95),
        adjusted_upper=hi,
        decision="within-margin" if hi < 0 else "inconclusive",
    )


def margins(a):
    # Require complete predictions across repeats on the comparison subset.
    possible = a[a.real_draws > 0].copy()
    if possible.empty:
        return pd.DataFrame()
    valid = possible[possible.valid == 1].copy()
    grouping = valid.groupby(["model", "template"])
    keep = (grouping.donor.transform("nunique") >= MIN_DONORS) & (
        grouping.giver_donor.transform("nunique") >= MIN_DONORS
    )
    valid = valid[keep]
    block = block_means(valid, ["mmd2_on_real_subset", "real_mmd2", "margin_delta"]).reset_index()
    n = block.groupby(KEYS).size()
    comparisons = int((n >= MIN_INFERENCE).sum())
    rows = []
    for key, g in possible.groupby(KEYS):
        part = block[(block.model == key[0]) & (block.direction == key[2])]
        cnt = valid[(valid.model == key[0]) & (valid.direction == key[2])]
        out = interval(part.margin_delta, key[2], comparisons)
        if len(cnt) != len(g):
            out["decision"] = "incomplete"
        rows.append(
            dict(
                zip(KEYS, key),
                eligible=len(g),
                evaluated=len(cnt),
                templates=cnt.template.nunique(),
                generated=part.mmd2_on_real_subset.mean(),
                real=part.real_mmd2.mean(),
                tests=comparisons,
                **out,
            )
        )
    return pd.DataFrame(rows)


def summarize(paths, output):
    a = task_means(read_scores(paths))
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    a.to_csv(output / "task_ranks.csv.gz", index=False, float_format="%.17g")
    directions, families, overall = endpoints(a)
    ni = margins(a)
    for name, f in zip(
        ["directions", "families", "overall", "noninferiority"], [directions, families, overall, ni]
    ):
        f.to_csv(output / (name + ".csv"), index=False, float_format="%.9g")
    meta = dict(
        protocol="mmd-v1",
        runs=[checksum(p / "grading.json") for p in paths],
        validity=VALIDITY,
        bootstrap=BOOTSTRAPS,
        seed=SEED,
        minimum_donors=MIN_INFERENCE,
        files={f.name: checksum(f) for f in sorted(output.glob("*.csv*"))},
    )
    (output / "analysis.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(
        overall.sort_values("rank")[["model", "tasks", "min_coverage", "mmd2", "rank"]].to_string(
            index=False
        )
    )
    if not ni.empty:
        print(ni.groupby("decision").size().to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("paths", type=Path, nargs="+")
    args = parser.parse_args()
    summarize(args.paths, args.output)
