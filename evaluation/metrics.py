"""Compare two unordered sets of eight cell profiles in receiver column order."""

from math import fsum, sqrt

import numpy as np
from scipy.spatial.distance import cdist


N_CELLS = 8
MAX_COUNT = 2**31 - 1


def validate(prediction, width):
    """Validate decoded JSON before conversion. Never round, clip or coerce counts."""
    if type(prediction) is not list or len(prediction) != N_CELLS:
        raise ValueError("expected eight rows")
    if width <= 0 or any(type(row) is not list or len(row) != width for row in prediction):
        raise ValueError("wrong row width")
    for row in prediction:
        for count in row:
            if type(count) is not int:
                raise ValueError("expected integer counts")
            if not 0 <= count <= MAX_COUNT:
                raise ValueError("count out of range")
    return np.asarray(prediction, dtype=np.float64)


def _compare(prediction, reference):
    x, y = (np.asarray(a, dtype=np.float64) for a in (prediction, reference))
    if x.ndim != 2 or x.shape != y.shape or x.shape[0] != N_CELLS or x.shape[1] == 0:
        raise ValueError("expected matching eight-row matrices")
    if not (np.isfinite(x).all() and np.isfinite(y).all()) or x.min() < 0 or y.min() < 0:
        raise ValueError("invalid count matrix")

    # fsum keeps the reduction stable under permutations of either set.
    u, v = np.log1p(x), np.log1p(y)
    scale = sqrt(x.shape[1])
    cross = fsum(cdist(u, v).flat)
    within_x = fsum(cdist(u, u).flat)
    within_y = fsum(cdist(v, v).flat)
    # The empirical energy discrepancy includes diagonal zeros. Spread excludes them.
    loss = fsum([2 * cross, -within_x, -within_y]) / (scale * N_CELLS**2)
    spread = abs(within_x - within_y) / (scale * N_CELLS * (N_CELLS - 1))
    return x, y, max(0.0, loss), spread


def energy(prediction, reference):
    """Empirical energy discrepancy using Euclidean distance on log1p counts / sqrt(width)."""
    return _compare(prediction, reference)[2]


def metrics(prediction, reference):
    """Return set losses and two descriptive diagnostics of the prediction alone."""
    x, y, loss, spread = _compare(prediction, reference)
    pooled = np.log1p(x.mean(axis=0)) - np.log1p(y.mean(axis=0))
    detection = (x > 0).mean(axis=0) - (y > 0).mean(axis=0)
    depth = fsum(np.log1p(x.sum(axis=1))) - fsum(np.log1p(y.sum(axis=1)))
    return {
        "energy": loss,
        "pooled_rmse": sqrt(np.mean(pooled**2)),
        "detection_mae": float(np.abs(detection).mean()),
        "spread_error": spread,
        "depth_error": abs(depth) / N_CELLS,
        "unique_fraction": len(np.unique(x, axis=0)) / N_CELLS,
        "zero_fraction": float((x == 0).all(axis=1).mean()),
    }
