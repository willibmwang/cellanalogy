"""Test response to C while holding both A and B fixed. Run after scoring the full suite."""

from collections import defaultdict
import gzip
from itertools import combinations, zip_longest
import json

import numpy as np
import pandas as pd

from alpha.build import checksum
from alpha.episodes import MIN_DONORS
from alpha.export import Reader
from .protocol import Case, Episode, digest, direction
from .metrics import validate
from .mmd import bandwidth, mmd2
from .runner import snapshot
from .scoring import win


def eligible_pairs(tasks, donors):
    supports = defaultdict(list)
    for t in tasks:
        supports[direction(t), tuple(t["anchors"]), tuple(t["A"]), tuple(t["B"])].append(t)
    families = defaultdict(list)
    for (domain, anchors, _, _), group in supports.items():
        for first, second in combinations(sorted(group, key=lambda t: t["target"]), 2):
            if first["target"] != second["target"]:
                families[domain, anchors, first["target"], second["target"]].append((first, second))
    for family, pairs in families.items():
        # Require joint support for both possible targets under the same three anchors.
        if all(len({donors[t[role][0]] for t, _ in pairs}) >= MIN_DONORS for role in "AB"):
            yield family, pairs


def target_score(x, y, a, b, sigma=1.0):
    if x is None or y is None:
        return dict(valid=0, target_win=0.0, target_gain=np.nan, tied=np.nan)
    gain = ((mmd2(x, b, sigma) - mmd2(x, a, sigma)) + (mmd2(y, a, sigma) - mmd2(y, b, sigma))) / 2
    return dict(valid=1, target_win=win(gain), target_gain=gain, tied=float(win(gain) == 0.5))


def target_rows(reader, manifest, path):
    config = manifest["config"]
    from .protocol import assignments

    tasks = [x.matched for x in assignments(list(reader.tasks()), reader, config["suite"])]
    donors = reader.data.obs.donor.tolist()
    families = list(eligible_pairs(tasks, donors))
    needed = {t["id"] for _, pairs in families for pair in pairs for t in pair}
    selected = {}
    with gzip.open(path, "rt") as stream:
        for t, line in zip_longest(tasks, stream):
            if not line or not t:
                raise ValueError("Wrong number of tasks")
            row = json.loads(line)
            if row["case"] != t["id"]:
                raise ValueError("Different order of tasks")
            if t["id"] not in needed:
                continue
            predictions = {}
            for method in manifest["models"]:
                try:
                    predictions[method] = validate(row["outputs"][method].get("prediction"), 64)
                except ValueError:
                    predictions[method] = None
            selected[t["id"]] = (row["support_sha256"], predictions)
    for i, ((domain, _, target1, target2), pairs) in enumerate(families):
        for first, second in pairs:
            h1, p1 = selected[first["id"]]
            h2, p2 = selected[second["id"]]
            if h1 != h2:
                raise ValueError("Unequal support in C comparison")
            # Same receiver panel by construction. Never compare independently ranked columns.
            ep = Episode(
                reader, Case(first, first), config["visibility"], config["context"], config["c_cells"]
            )
            if h1 != digest(ep.support()):
                raise ValueError("Target pair support changed")
            sigma = bandwidth(ep.support()["B"])
            a = ep.reference()
            b = ep.y[second["D"]][:, ep.dest_cols].toarray()
            for method in manifest["models"]:
                yield dict(
                    model=method,
                    direction=domain,
                    family=i,
                    donor=donors[first["B"][0]],
                    target1=target1,
                    target2=target2,
                    **target_score(p1[method], p2[method], a, b, sigma)
                )


def score_targets(path, root=None):
    manifest = json.loads((path / "run.json").read_text())
    grading = json.loads((path / "grading.json").read_text())
    predictions = path / "predictions.jsonl.gz"
    if manifest["config"]["suite"] == "donor":
        raise ValueError("Donor swaps use a different panel and cannot test C")
    if not (
        grading.get("protocol") == "mmd-v1"
        and grading["models"] == manifest["models"]
        and grading["config"] == manifest["config"]
        and grading["predictions_sha256"] == manifest["predictions_sha256"] == checksum(predictions)
    ):
        raise ValueError("Predictions or configuration changed after grading")
    reader = Reader(root) if root else Reader()
    if manifest["manifest_sha256"] != snapshot(reader)["manifest_sha256"]:
        raise ValueError("Wrong data version")
    frame = pd.DataFrame(target_rows(reader, manifest, predictions))
    if frame.empty:
        raise ValueError("No jointly supported target pairs")
    keys = ["model", "direction"]
    quantities = ["valid", "target_win", "target_gain", "tied"]
    sizes = frame.groupby(keys).agg(
        families=("family", "nunique"),
        comparisons=("family", "size"),
        donors=("donor", "nunique"),
        valid_pairs=("valid", "sum"),
    )
    averages = (
        frame.groupby(keys + ["donor", "target1", "target2"])[quantities]
        .mean()
        .groupby(level=keys + ["donor"])
        .mean()
        .groupby(level=keys)
        .mean()
    )
    report = sizes.join(averages).reset_index()
    report.to_csv(path / "by_target_pair.csv", index=False, float_format="%.9g")
    audit = dict(
        protocol="mmd-v1",
        predictions=manifest["predictions_sha256"],
        table=checksum(path / "by_target_pair.csv"),
    )
    (path / "target_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(
        report.groupby("model").agg(
            comparisons=("comparisons", "sum"), target_win=("target_win", "mean"), tied=("tied", "mean")
        )
    )
    return report
