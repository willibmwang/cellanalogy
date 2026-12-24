"""Paired local controls using nested query sizes, label masking and B-only context."""

import argparse
import json
from alpha.build import checksum
from alpha.export import Reader
from pathlib import Path
import pandas as pd
from alpha.episodes import SEED
from .protocol import release_id
from .runner import collect, snapshot
from .scoring import score_run

SEEDS = [SEED, 20311224, 20361224, 20411224, 20461224]
CONDITIONS = {
    "C16": {},
    "C8": {"c_cells": 8},
    "C4": {"c_cells": 4},
    "C1": {"c_cells": 1},
    "masked": {"visibility": "masked"},
    "B-only": {"context": "b", "method": "poisson-b"},
}


def run(path, suite):
    records = []
    release = snapshot(Reader())
    hashes = {}
    for seed in SEEDS:
        for label, params in CONDITIONS.items():
            folder = path / f"{seed}-{label}"
            if not (folder / "run.json").exists():
                collect(folder, suite=suite, seed=seed, **{"method": "poisson-abc", **params})
            if not (folder / "grading.json").exists():
                score_run(folder)
            card = json.loads((folder / "grading.json").read_text())
            expected = dict(suite=suite, seed=seed, visibility="named", context="ab", c_cells=16)
            expected.update({k: v for k, v in params.items() if k != "method"})
            if (
                card["config"] != expected
                or card["models"] != [params.get("method", "poisson-abc")]
                or card.get("protocol") != "mmd-v1"
                or release_id(card) != release_id(release)
                or checksum(folder / "scores.csv.gz") != card["scores_sha256"]
            ):
                raise ValueError("Cached release, configuration or score mismatch")
            hashes[folder.name] = card["scores_sha256"]
            table = pd.read_csv(folder / "scores.csv.gz")
            if not table.valid.eq(1).all():
                raise ValueError("Invalid local comparator")
            if label == "C16":
                base = table.set_index("task").mmd2
            if set(base.index) != set(table.task):
                raise ValueError("Condition mismatch")
            table["change"] = table.mmd2 - table.task.map(base)
            stats = (
                table.groupby(["family", "direction", "donor", "target"])[
                    ["mmd2", "change", "win_vs_copy"]
                ]
                .mean()
                .groupby(level=[0, 1, 2])
                .mean()
                .groupby(level=[0, 1])
                .mean()
                .reset_index()
            )
            records.append(stats.assign(seed=seed, condition=label))
    frame = pd.concat(records)
    frame.to_csv(path / "by_seed.csv", index=False, float_format="%.9g")
    grouped = (
        frame.groupby(["seed", "condition", "family"])[["mmd2", "change", "win_vs_copy"]]
        .mean()
        .groupby(level=["condition", "family"])
        .agg(
            mmd2=("mmd2", "mean"),
            seed_sd=("mmd2", "std"),
            delta_vs_C16=("change", "mean"),
            win_vs_copy=("win_vs_copy", "mean"),
        )
    )
    grouped.to_csv(path / "controls.csv", float_format="%.9g")
    (path / "ablation.json").write_text(
        json.dumps(
            dict(
                **release,
                suite=suite,
                seeds=SEEDS,
                score_hashes=hashes,
                controls_sha256=checksum(path / "controls.csv"),
                seed_table_sha256=checksum(path / "by_seed.csv"),
            ),
            indent=2,
        )
        + "\n"
    )
    print(grouped)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--suite", choices=["pilot", "balanced"], default="balanced")
    args = parser.parse_args()
    run(args.path, args.suite)
