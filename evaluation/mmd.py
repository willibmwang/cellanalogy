"""Multiscale Gaussian MMD squared on count profiles. Select scale from visible B only."""

from math import isfinite

import numpy as np
from scipy.spatial.distance import cdist, pdist

SCALES = (0.5, 1.0, 2.0)


def _transform(counts):
    x = np.asarray(counts, dtype=np.float64)
    if x.ndim != 2 or min(x.shape) == 0 or not np.isfinite(x).all() or np.any(x < 0):
        raise ValueError("Expected a nonempty finite nonnegative matrix")
    return np.log1p(x)


def bandwidth(B):
    """Median strictly positive Euclidean distance, falling back to one for identical anchors."""
    distances = pdist(_transform(B))
    positive = distances[distances > 0]
    return float(np.median(positive)) if positive.size else 1.0


def gram(x, y, sigma):
    if not isfinite(sigma) or sigma <= 0:
        raise ValueError("Bandwidth must be positive and finite")
    a, b = _transform(x), _transform(y)
    distance = cdist(a, b, "sqeuclidean") * (-0.5 / (sigma * sigma))
    return (np.exp(distance * 4) + np.exp(distance) + np.exp(distance * 0.25)) / 3


def estimates(x, y, sigma):
    """Return empirical V and signed unbiased U estimates. The two sets may differ in size."""
    n, m = len(x), len(y)
    if min(n, m) < 2:
        raise ValueError("Each set needs at least two cells")
    joint = np.vstack((x, y))
    k = gram(joint, joint, sigma)
    a = k[:n, :n].sum()
    b = k[n:, n:].sum()
    cross = 2 * k[:n, n:].mean()
    v = a / (n * n) + b / (m * m) - cross
    u = (a - n) / (n * (n - 1)) + (b - m) / (m * (m - 1)) - cross
    return (0.0 if abs(v) < 1e-14 else max(0.0, float(v))), float(u)


def mmd2(x, y, sigma):
    return estimates(x, y, sigma)[0]


def real_redraws(pool, reference, indices, sigma):
    """One kernel for all redraws. Indices address the disjoint spare-cell pool only."""
    n = len(pool)
    idx = np.asarray(indices)
    if idx.ndim != 2 or idx.shape[1] != len(reference) or not idx.size:
        raise ValueError("Expected equal-sized reference draws")
    if idx.min() < 0 or idx.max() >= n or not np.all(np.diff(np.sort(idx, axis=1), axis=1)):
        raise ValueError("Draws must contain distinct, in-bounds rows")
    joint = np.vstack((pool, reference))
    k = gram(joint, joint, sigma)
    a = k[idx[:, :, None], idx[:, None, :]].mean(axis=(1, 2))
    cross = k[:n, n:].mean(axis=1)[idx].mean(axis=1)
    return np.maximum(a + k[n:, n:].mean() - 2 * cross, 0.0)
