"""Offline prostate pair inventory. The standard three-anchor scorer cannot run this design."""

from collections import defaultdict
from itertools import combinations, permutations
import json
from pathlib import Path

from alpha.episodes import MIN_DONORS, QUOTAS
from alpha.export import Reader
from evaluation.calibration import pools
from evaluation.protocol import digest, direction
from evaluation.runner import snapshot

SOURCES = {"prostate_mouse", "prostate_human"}
SIZE = 10


def _blocks(task, obs, role, query):
    """Take only the first ten original anchor rows of each type, in their original role."""
    rows, tail = task[role], task[query]
    source = task["giver" if role == "A" else "receiver"]
    if len(rows) != sum(QUOTAS) or len(tail) != (16 if query == "C" else 8):
        raise ValueError("Invalid source task budget")
    if len(set(rows + tail)) != len(rows) + len(tail):
        raise ValueError("Repeated cells")
    if any(not 0 <= i < len(obs) for i in rows + tail):
        raise ValueError("Cell outside the release")
    unit = obs[rows[0]][:3]
    blocks = {}
    start = 0
    for label, size in zip(task["anchors"], QUOTAS, strict=True):
        chunk = rows[start : start + size]
        blocks[label] = tuple(chunk[:SIZE])
        if any(obs[i] != (*unit, label, "context") for i in chunk):
            raise ValueError("Inconsistent anchor context")
        start += size
    part = "context" if query == "C" else "reference"
    if unit[0] != source or any(obs[i] != (*unit, task["target"], part) for i in tail):
        raise ValueError("Target source, donor, unit, label or partition mismatch")
    return blocks


def _join(groups, labels, obs):
    # Intersect the literal A and B blocks separately across the two query types.
    sides = []
    rotations = []
    for group in groups:
        ac, bd, original = {}, {}, set()
        for t, a, b in group:
            if not all(k in a and k in b for k in labels):
                continue
            x, y = (part[labels[0]] + part[labels[1]] for part in (a, b))
            for index, rows, key in [(ac, x, "C"), (bd, y, "D")]:
                if index.setdefault(rows, t[key]) != t[key]:
                    raise ValueError("Ambiguous original target rows")
            original.add((x, y))
        sides.append((ac, bd))
        rotations.append(original)

    def common(role):
        blocks = sides[0][role].keys() & sides[1][role].keys()
        by_donor = {obs[b[0]][1]: b for b in sorted(blocks)}
        return sorted(by_donor.values())

    left, right = common(0), common(1)
    if len(left) != MIN_DONORS or len(right) != MIN_DONORS:
        return
    # Prefer original rotations shared by both targets, then break ties by row order.
    shared = rotations[0] & rotations[1]
    order = max(permutations(right), key=lambda bs: len(shared.intersection(zip(left, bs))))
    for x, y in zip(left, order):
        yield x, y, [(ac[x], bd[y]) for ac, bd in sides]


def build(reader, tasks):
    """Make optional 20/20/16/8 contrasts in memory. Input must be the original release."""
    fields = ("source", "donor", "unit", "cell_type", "partition")
    obs = list(zip(*(reader.data.obs[k] for k in fields)))
    groups = defaultdict(lambda: defaultdict(list))
    for t in tasks:
        if {t["giver"], t["receiver"]} != SOURCES:
            continue
        if t["track"] != "species" or t["modalities"] != ["rna", "rna"]:
            raise ValueError("Expected a cross-species RNA task")
        if len(set(t["anchors"] + [t["target"]])) != 4:
            raise ValueError("Expected four distinct types")
        a = _blocks(t, obs, "A", "C")
        b = _blocks(t, obs, "B", "D")
        groups[t["giver"], t["receiver"]][t["target"]].append((t, a, b))

    result = []
    for (giver, receiver), targets in sorted(groups.items()):
        for pair in combinations(sorted(targets), 2):
            source = [targets[k] for k in pair]
            common = [{k for _, a, _ in group for k in a} for group in source]
            for labels in combinations(sorted((common[0] & common[1]) - set(pair)), 2):
                for x, y, tails in _join(source, labels, obs):
                    queries = []
                    for target, (c, d) in zip(pair, tails):
                        task = dict(
                            track="species",
                            giver=giver,
                            receiver=receiver,
                            modalities=["rna", "rna"],
                            anchors=list(labels),
                            target=target,
                            A=list(x),
                            B=list(y),
                            C=list(c),
                            D=list(d),
                        )
                        task["id"] = "prostate2-" + digest(task)
                        queries.append(task)
                    result.append(tuple(queries))
    return result


def summary(reader, tasks, pairs):
    """Count spare rows against all original exposures. Recheck donors after filtering."""
    spare = pools(reader, tasks)
    donors = reader.data.obs.donor.tolist()
    grouped = defaultdict(lambda: defaultdict(list))
    for a, b in pairs:
        grouped[direction(a)][tuple(a["anchors"]), a["target"], b["target"]].append((a, b))
    for domain, families in sorted(grouped.items()):
        eligible = 0
        references = set()
        for group in families.values():
            references.update(t["D"][0] for pair in group for t in pair)
            ok = [p for p in group if all(len(spare[t["D"][0]]) >= 8 for t in p)]
            if all(len({donors[a[k][0]] for a, _ in ok}) >= MIN_DONORS for k in "AB"):
                eligible += len(ok)
        yield dict(
            direction=domain,
            families=len(families),
            pairs=sum(map(len, families.values())),
            receiver_targets=len(references),
            eligible_pairs=eligible,
            spare_cells=len({i for ref in references for i in spare[ref]}),
        )


if __name__ == "__main__":
    reader = Reader()
    manifest = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
    if snapshot(reader)["manifest_sha256"] != digest(json.loads(manifest.read_bytes())):
        raise ValueError("Expected alpha-003 development inputs")
    tasks = list(reader.tasks())
    print(json.dumps(list(summary(reader, tasks, build(reader, tasks))), indent=2))
