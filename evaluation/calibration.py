"""Organizer-only real-cell reference, constructed without consulting expression values."""

from collections import defaultdict
from itertools import combinations
from math import comb
import random

import numpy as np

from alpha.episodes import MIN_DONORS, SEED
from .protocol import digest, direction

DRAWS = 100
MARGIN = 0.10


def draw_indices(n, key):
    if n < 8:
        raise ValueError("Fewer than eight unused measured cells")
    if comb(n, 8) <= DRAWS:
        return np.asarray(list(combinations(range(n), 8)))
    rng = random.Random(digest([SEED, "real-v1", key]))
    selected = set()
    while len(selected) < DRAWS:
        selected.add(tuple(sorted(rng.sample(range(n), 8))))
    return np.asarray(sorted(selected))


def pools(reader, tasks):
    used = {i for t in tasks for k in "ABCD" for i in t[k]}
    obs = reader.data.obs
    keys = list(zip(obs.source, obs.donor, obs.unit, obs.cell_type))
    spare = defaultdict(list)
    for i, (k, part) in enumerate(zip(keys, obs.partition)):
        if part == "context" and i not in used:
            spare[k].append(i)
    return {t["D"][0]: spare[keys[t["D"][0]]] for t in tasks}


def template(t):
    return digest([direction(t), t["anchors"], t["target"]])


def eligible(tasks, spare, donors):
    groups = defaultdict(list)
    for t in tasks:
        if len(spare[t["D"][0]]) >= 8:
            groups[template(t)].append(t)
    return {
        t["id"]
        for group in groups.values()
        if all(len({donors[x[k][0]] for x in group}) >= MIN_DONORS for k in "AB")
        for t in group
    }
