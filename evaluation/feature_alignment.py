"""M3 feature audit for a verified alpha release. Never infer orthologs from names.

Inputs are global RNA column indices. Apply each giver order to A and C, each
receiver order to B and D, and index IDs and names with the same columns.
"""

from collections import Counter, defaultdict
from copy import copy
from numbers import Integral
import re

import numpy as np

from alpha.episodes import QUOTAS
from .protocol import digest


VERSION = "mtg-ortholog-v1"
CONDITIONS = ("native", "shuffled", "aligned", "common")
GIVERS = ("mtg_marmoset", "mtg_rhesus")
HUMAN = "mtg_human"
MTG = (*GIVERS, HUMAN)
STATES = ("usable", "empty", "unmapped", "one_to_many", "duplicated", "ambiguous", "unavailable")


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _targets(value):
    # The released author column is scalar. Never pick one of several candidates.
    keys = value if isinstance(value, (tuple, list)) else re.split(r"[,;|]", _text(value))
    return tuple(_text(key) for key in keys if _text(key))


def _classify(source, rows):
    """Check uniqueness against the whole source, before taking any panel."""
    ids, symbols, hits = Counter(), Counter(), Counter()
    id_keys, name_keys = defaultdict(set), defaultdict(set)
    for _, fid, name, keys in rows:
        ids[fid] += 1
        symbols[name] += 1
        hits.update(keys)
        id_keys[fid].update(keys)
        name_keys[name].update(keys)
    for col, fid, name, keys in rows:
        if not fid or not name:
            state = "empty"
        elif len(id_keys[fid]) > 1 or len(name_keys[name]) > 1:
            state = "one_to_many"
        elif ids[fid] > 1 or symbols[name] > 1:
            state = "duplicated"
        elif not keys:
            state = "unmapped"
        elif hits[keys[0]] > 1 or (source == HUMAN and name != keys[0]):
            state = "ambiguous"
        else:
            state = "usable"
        yield col, state, keys[0] if state == "usable" else None


def _counts(states):
    counts = Counter(states)
    return {state: counts[state] for state in STATES}


def _indices(values, size, limit):
    cols = tuple(values)
    if (len(cols) != size or len(set(cols)) != size or
            any(not isinstance(i, Integral) or isinstance(i, bool) or not 0 <= i < limit for i in cols)):
        raise ValueError("Expected unique in-bounds indices")
    return tuple(map(int, cols))


class Alignment:
    """Build once from reader.data.var. Only the three MTG sources have an author map."""

    def __init__(self, var):
        self._var = var
        self._source = var["source"].to_numpy()
        self._symbol = var["symbol"].to_numpy()
        ids = var["feature_id"].to_numpy()
        self._state, self._gene = {}, {}
        self._lookup = {s: {} for s in MTG}
        self.source_counts = {}
        mapping = {}
        for source, count in Counter(self._source).items():
            if source not in MTG or "ortholog" not in var:
                self.source_counts[source] = dict(_counts([]), unavailable=count)
                continue
            ortholog = var["ortholog"].to_numpy()
            rows = [(int(i), _text(ids[i]), _text(self._symbol[i]), _targets(ortholog[i]))
                    for i in np.flatnonzero(self._source == source)]
            mapping[source] = rows
            for col, state, gene in _classify(source, rows):
                self._state[col] = state
                if gene is not None:
                    self._gene[col] = gene
                    self._lookup[source][gene] = col
            self.source_counts[source] = _counts(self._state[r[0]] for r in rows)
        self.mapping_sha256 = digest(mapping)
        shared = set.intersection(*(set(self._lookup[s]) for s in MTG))
        self._human = np.array(sorted(self._lookup[HUMAN][g] for g in shared), dtype=int)
        self._eligible = set(self._human)
        self.eligible = len(shared)

    def _columns(self, source, cols):
        cols = _indices(cols, 64, len(self._source))
        if any(self._source[i] != source for i in cols):
            raise ValueError("RNA panel includes a column from another source")
        return cols

    def overlap(self, giver, giver_cols, receiver, receiver_cols):
        """Native RNA panel overlap for one support and direction, before reselection."""
        left = self._columns(giver, giver_cols)
        right = self._columns(receiver, receiver_cols)
        a, b = ({self._gene[i] for i in cols if i in self._gene} for cols in (left, right))
        x, y = ({_text(self._symbol[i]).casefold() for i in cols} for cols in (left, right))
        available = giver in MTG and receiver in MTG and "ortholog" in self._var
        shared = len(a & b)
        same = sum(i in self._gene and self._gene[i] == self._gene.get(j) for i, j in zip(left, right))
        return dict(
            giver=_counts(self._state.get(i, "unavailable") for i in left),
            receiver=_counts(self._state.get(i, "unavailable") for i in right),
            shared=shared if available else None,
            shared_fraction=shared / 64 if available else None,
            jaccard=shared / len(a | b) if available and a | b else None,
            same_index=same if available else None,
            casefold_symbol_overlap=len((x & y) - {""}),
        )

    def plan(self, reader, task, seed=11):
        """Return native and matched RNA columns, or None below 64 three-way genes."""
        giver = task["giver"]
        if (task["track"] != "species" or giver not in GIVERS or task["receiver"] != HUMAN
                or tuple(task["modalities"]) != ("rna", "rna")):
            raise ValueError("Expected MTG animal to human RNA transfer")
        if reader.data.var is not self._var:
            raise ValueError("Use the reader whose feature table was indexed")
        sources = reader.data.obs.source
        for role, source in (("A", giver), ("B", HUMAN)):
            rows = _indices(task[role], sum(QUOTAS), len(sources))
            if not (sources.iloc[list(rows)] == source).all():
                raise ValueError("Anchor rows from the wrong source")
        if self.eligible < 64:
            return None

        native = tuple(self._columns(source, reader.panel(task, side, 64)[2])
                       for side, source in enumerate((giver, HUMAN)))
        b = native[1]
        if not self._eligible.issuperset(b):
            # Reuse Reader's exact detection/spread ranking and ties. Bypass the
            # original bound cache, leaving its columns and native packets intact.
            restricted = copy(reader)
            restricted.columns = {HUMAN: self._human}
            b = self._columns(HUMAN, restricted._panel(HUMAN, "rna", tuple(task["B"]), 64)[2])
        a = tuple(self._lookup[giver][self._gene[i]] for i in b)

        def permute(label):
            key = digest([VERSION, seed, label, b])
            return sorted(range(64), key=lambda i: digest([key, i]))

        shuffled = tuple(a[i] for i in permute(giver))
        common = permute("common")
        return dict(native=native, shuffled=(shuffled, b), aligned=(a, b),
                    common=(tuple(a[i] for i in common), tuple(b[i] for i in common)))


def restore_order(matrix, current_cols, desired_cols):
    """Reorder a dense output by identity. Never substitute a different gene set."""
    current, desired = tuple(current_cols), tuple(desired_cols)
    matrix = np.asarray(matrix)
    if (matrix.ndim != 2 or matrix.shape[1] != 64 or len(current) != 64 or len(desired) != 64
            or len(set(current)) != 64 or set(current) != set(desired)):
        raise ValueError("Expected a permutation of the same 64 columns")
    where = {col: i for i, col in enumerate(current)}
    return matrix[:, [where[i] for i in desired]]
