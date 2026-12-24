"""Development-only check of within-donor reproducibility on disjoint measured cells."""

from collections import defaultdict
from itertools import groupby
import json
import numpy as np

from .coverage import table
from .donor_controls import cases
from .episodes import SEED
from .export import Reader


def normalize(x):
    """Log counts per 10,000, unit norm for cosine similarity. Zero rows tie."""
    x = np.log1p(x * 10000.0 / np.maximum(x.sum(axis=1, keepdims=True), 1))
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-15)


def wins(x, candidates, correct):
    scores = normalize(x) @ normalize(candidates).T
    best = np.isclose(scores, scores.max(axis=1, keepdims=True), atol=1e-12, rtol=1e-12)
    return float(np.mean(best[:, correct] / best.sum(axis=1)))


def anchor_check(reader):
    """Does a pooled B match its own D better than a different donor's B?

    This ignores the giver and tests for a shortcut, without generating any cells.
    Each donor gets equal weight and so does each target within a donor.
    """
    obs = reader.data.obs
    keys = list(zip(obs.source, obs.donor, obs.cell_type))
    groups = {t["id"]: keys[t["D"][0]] for t in reader.tasks()}
    diffs = defaultdict(list)
    for _, batch in groupby(cases(reader), key=lambda item: item[0]["comparison"]):
        rows, inputs, refs = zip(*batch)
        b = normalize(np.array([x["B"] for x in inputs]).sum(axis=1))
        d = normalize(np.array(refs).sum(axis=1))
        positions = {r["matched_bd"]: i for i, r in enumerate(rows)}
        for i, row in enumerate(rows):
            j = positions[row["swapped_b"]]
            diff = float((b[i] - b[j]) @ d[i])
            win = 0.5 if abs(diff) < 1e-12 else float(diff > 0)
            diffs[groups[row["matched_bd"]]].append((win, diff))
    for src in ["all", *sorted({k[0] for k in diffs})]:
        donors = defaultdict(list)
        count = 0
        for (source, donor, _), values in diffs.items():
            if source == src or src == "all":
                count += len(values)
                donors[source, donor].append(np.mean(values, axis=0))
        if not donors:
            continue
        win_rate, delta = np.mean([np.mean(v, axis=0) for v in donors.values()], axis=0)
        yield dict(
            source=src,
            donors=len(donors),
            donor_targets=sum(map(len, donors.values())),
            comparisons=count,
            matched_win_rate=round(float(win_rate), 5),
            mean_cosine_gain=round(float(delta), 6),
        )


def measure(reader, draws=25):
    # Source, target and donor are all known to the evaluator. No cross-study linkage.
    o = reader.data.obs
    keys = list(zip(o.source, o.cell_type, o.donor))
    used = set()
    references = {}
    for t in reader.tasks():
        for role in "ABCD":
            used.update(t[role])
        if t["track"] == "species" and o.species.iat[t["D"][0]] == "Human":
            key = keys[t["D"][0]]
            first = references.setdefault(key, t)
            if first["D"] != t["D"]:
                raise ValueError("Expected one fixed reference per donor and target")
    unused = defaultdict(list)
    for i, key in enumerate(keys):
        if i not in used and o.partition.iat[i] == "context":
            unused[key].append(i)
    strata = defaultdict(list)
    for key in sorted(references):
        if len(unused[key]) >= 8:
            strata[key[:2]].append(key)
    rng = np.random.default_rng(SEED)
    results = defaultdict(list)
    for (source, label), group in sorted(strata.items()):
        if len(group) < 3:
            continue
        cols = reader.columns[source]
        native = reader.data.X
        target = np.vstack(
            [np.asarray(native[references[k]["D"]][:, cols].sum(axis=0)).ravel() for k in group]
        )
        for i, k in enumerate(group):
            rows = np.stack([rng.choice(unused[k], 8, replace=False) for _ in range(draws)])
            real = np.vstack([np.asarray(native[r][:, cols].sum(axis=0)).ravel() for r in rows])
            # Use the first existing episode's B-selected panel for this query and ALL alternatives.
            _, _, selected = reader.panel(references[k], 1, 64)
            subset = np.searchsorted(cols, selected)
            if not np.array_equal(cols[subset], selected):
                raise ValueError("Panel outside receiver domain")
            result = (1 / len(group), wins(real[:, subset], target[:, subset], i), wins(real, target, i))
            results[source].append(result)
            results["all"].append(result)
    for source, values in sorted(results.items()):
        null, compact, full = np.mean(values, axis=0)
        yield dict(
            source=source,
            source_types=round(sum(v[0] for v in values)),
            donor_targets=len(values),
            redraws_per_group=draws,
            chance=round(float(null), 5),
            panel64=round(float(compact), 5),
            native=round(float(full), 5),
        )


if __name__ == "__main__":
    reader = Reader()
    output = reader.path / "metadata"
    output.mkdir(exist_ok=True)
    for filename, analyze in [("reliability.csv", measure), ("anchor_check.csv", anchor_check)]:
        rows = list(analyze(reader))
        print(filename, json.dumps(rows, indent=2))
        if rows:
            table(output / filename, rows)
