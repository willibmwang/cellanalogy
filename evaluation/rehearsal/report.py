"""Rebuild aggregate development tables after the separate practice and private grading runs."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..protocol import release_id


def report(paths, blind, paired, output):
    output.mkdir(exist_ok=True, parents=True)
    curves, directions = [], []
    reference, release = None, None
    for path in paths:
        manifest = json.loads((path / "rehearsal.json").read_text())
        if not manifest["feedback"] or manifest["policy"] != "scripted" or manifest["budget"] != 8:
            raise ValueError("Use the complete scripted development runs")
        seed = manifest["seed"]
        frame = pd.read_csv(path / "private.csv.gz")
        series = frame.pivot(index="task", columns="probes", values="choice")
        if reference is None:
            reference = series.index
            release = release_id(manifest)
            control = pd.read_csv(blind / "private.csv.gz").set_index("task").sort_index()
            start = frame[frame.probes == 1].set_index("task").sort_index()
            stop = frame[frame.probes == 8].set_index("task").sort_index()
            if not (
                start.index.equals(control.index)
                and (control.probes == 8).all()
                and start.hidden_loss.equals(control.hidden_loss)
                and np.allclose(
                    (stop.uniform_loss - start.hidden_loss)
                    / (stop.uniform_loss + start.hidden_loss + 1e-12),
                    control.vs_uniform,
                )
            ):
                raise ValueError("Unmatched no-feedback run")
        if not reference.equals(series.index) or release_id(manifest) != release:
            raise ValueError("Different episodes or release")
        summaries = pd.read_csv(path / "curve.csv").set_index("probes")
        for i, k in enumerate([1, 2, 4, 8]):
            subset = frame[frame.probes == k]
            previous = [1, 1, 2, 4][i]
            curves.append(
                dict(
                    seed=seed,
                    probes=k,
                    episodes=len(subset),
                    raw_ignore_c=int(series[k].str.endswith("/all").sum()),
                    raw_switches_since_previous=int((series[k] != series[previous]).sum()),
                    **summaries.loc[k].to_dict()
                )
            )
        directions.append(pd.read_csv(path / "directions.csv").assign(seed=seed))
    combined = pd.DataFrame(curves)
    if combined.duplicated(["seed", "probes"]).any():
        raise ValueError("Repeated run seed")
    combined.to_csv(output / "curve.csv", index=False, float_format="%.9g")
    pd.concat(directions).to_csv(output / "directions.csv", index=False, float_format="%.9g")
    cols = ["rehearsal_gain", "hidden_gain", "vs_copy", "improved", "worsened"]
    print(combined.groupby("probes")[cols].mean().to_string())
    pairs = pd.read_csv(paired / "paired.csv")
    if pairs.donors.min() < 3:
        raise ValueError("Insufficient donor replication")
    pairs.to_csv(output / "paired.csv", index=False, float_format="%.9g")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--blind", type=Path, required=True)
    parser.add_argument("--paired", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    report(**vars(parser.parse_args()))
