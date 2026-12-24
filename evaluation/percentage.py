"""Descriptive 0–100 real-cell tolerance score. Does not alter raw ranking or inference."""

import argparse
from pathlib import Path
import pandas as pd

from .analysis import KEYS, block_means, read_scores
from .calibration import MARGIN


def summarize(frame):
    """Threshold each attempt, average repeats, then use the benchmark's donor hierarchy."""
    if frame.empty:
        raise ValueError("No assigned forecasts")
    group = KEYS + ["donor", "target", "task"]
    possible = frame.loc[frame.real_draws > 0].copy()
    if possible.empty:
        raise ValueError("No eligible comparisons. Score is unavailable.")
    if possible.loc[possible.valid.eq(1), ["mmd2", "real_mmd2"]].isna().any().any():
        raise ValueError("Missing distance for a valid eligible forecast")
    possible["hit"] = possible.valid.eq(1) & possible.mmd2.le((1 + MARGIN) * possible.real_mmd2)
    tasks = possible.groupby(group)[["hit", "valid"]].mean().reset_index()
    donors = block_means(tasks, ["hit"])
    directions = donors.groupby(level=KEYS).mean().reset_index()
    board = possible.groupby("model").agg(
        eligible_tasks=("task", "nunique"),
        eligible_attempts=("hit", "size"),
        within_tolerance=("hit", "sum"),
        valid_attempts=("valid", "sum"),
    )
    board["directions"] = directions.groupby("model").size()
    board["score_out_of_100"] = directions.groupby("model").hit.mean() * 100
    return board.reset_index()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+", help="Compatible graded run directories")
    args = parser.parse_args()
    print(summarize(read_scores(args.paths)).to_csv(index=False, float_format="%.6f"), end="")
