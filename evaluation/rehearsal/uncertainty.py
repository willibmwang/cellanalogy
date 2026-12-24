"""Exploratory receiver-donor Bayesian bootstrap for paired, equal-direction changes."""

import numpy as np
import pandas as pd

from alpha.episodes import SEED

DRAWS = 5000


def blocked_interval(delta, weights):
    """One positive weight per receiver donor, shared across all directions containing that donor."""
    direction_means = []
    total = np.zeros(len(weights))
    for _, series in delta.groupby(level="direction"):
        columns = series.index.get_level_values("donor")
        w = weights.loc[:, columns].to_numpy()
        direction_means.append(np.average(series))
        draw = (w * series.to_numpy()).sum(axis=1) / w.sum(axis=1)
        total += draw
    low, high = np.quantile(total / len(direction_means), [0.025, 0.975])
    return dict(change=np.mean(direction_means), lower=low, upper=high)


def intervals(frame, paired=False, draws=DRAWS):
    """Pair before resampling. Positive changes favor the named policy for every metric."""
    donors = sorted(frame.donor.unique())
    weights = pd.DataFrame(
        np.random.default_rng(SEED).exponential(size=(draws, len(donors))), columns=donors
    )
    ids = ["mode", "probes", "direction", "donor", "target"]
    metrics = ["mmd2", "query_gain", "query_win"] if paired else ["mmd2"]
    # Average seeds and episodes within donor and target, then targets within donor.
    cells = frame.groupby(ids)[metrics].mean().groupby(level=ids[:-1]).mean()
    rows = []
    for metric in metrics:
        table = cells[metric].unstack(["mode", "probes"])
        if table.isna().any().any():
            raise ValueError("A paired contrast is missing a receiver donor")
        for mode in ("distribution", "specificity"):
            for k in (2, 4):
                controls = [("blind", k), (mode, 1)]
                if mode == "specificity":
                    controls.append(("distribution", k))
                if paired:
                    controls.append(("fixed-nearest", 0))
                for baseline in controls:
                    delta = table[mode, k] - table[baseline]
                    if metric == "mmd2":
                        delta = -delta
                    rows.append(
                        dict(
                            metric=metric,
                            mode=mode,
                            probes=k,
                            baseline=baseline[0],
                            baseline_probes=baseline[1],
                            donors=len(donors),
                            draws=draws,
                            **blocked_interval(delta, weights)
                        )
                    )
    return pd.DataFrame(rows)
