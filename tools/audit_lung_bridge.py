"""Count possible paired RNA transfers between the two human lung studies in alpha-003.

Run from the repository root with python -m tools.audit_lung_bridge. Existing visible
rows, hidden rows and unused calibration cells keep their original roles. No new cells
or independent donors are implied. Study and assay chemistry change together.
"""

from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path

from alpha.episodes import MIN_DONORS, QUOTAS, unique_donors
from alpha.export import Reader
from evaluation.protocol import digest
from evaluation.runner import snapshot

LUNG = ("tabula_human", "travaglini_human")


def inventory(reader):
    card = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
    if snapshot(reader)["manifest_sha256"] != digest(json.loads(card.read_bytes())):
        raise ValueError("Expected the pinned alpha-003 development release")
    visible, hidden = set(), set()
    for t in reader.tasks():
        for role in "ABC":
            visible.update(t[role])
        hidden.update(t["D"])
    if visible & hidden:
        raise ValueError("A visible row is also used for D")

    obs = reader.data.obs
    abc, d, spares = Counter(), Counter(), Counter()
    for i, key in enumerate(zip(obs.source, obs.donor, obs.unit, obs.cell_type)):
        if key[0] not in LUNG:
            continue
        if obs.partition.iat[i] == "context":
            (abc if i in visible else spares)[key] += 1
        elif i in hidden:
            d[key] += 1

    units = defaultdict(set)
    for key, n in abc.items():
        source, donor, unit, label = key
        for quota in set(QUOTAS):
            if n >= quota:
                units[source, label, quota].add((donor, unit))
        # Preserve the original reciprocal target quota on each side.
        if n >= 16 and d[key] == 8:
            units[source, label, "target"].add((donor, unit))
            if spares[key] >= 8:
                units[source, label, "calibrated"].add((donor, unit))
    return units


def capacity(units, giver, receiver):
    """Choose both targets before rotating donors, sharing one A/B and donor per side."""
    labels = {label for _, label, _ in units if label.startswith("CL:")}
    target_pairs = set()
    templates = rotations = 0
    for x, y in combinations(sorted(labels), 2):
        left = units[giver, x, "target"] & units[giver, y, "target"]
        right = units[receiver, x, "calibrated"] & units[receiver, y, "calibrated"]
        if min(unique_donors(left), unique_donors(right)) < MIN_DONORS:
            continue
        for triple in combinations(sorted(labels - {x, y}), 3):
            # Count each anchor triple once, using the first valid 11/11/10 assignment.
            for small in triple:
                order = [a for a in triple if a != small] + [small]
                counts = []
                for study, pool in ((giver, left), (receiver, right)):
                    matches = pool.intersection(
                        *(units[study, a, n] for a, n in zip(order, QUOTAS))
                    )
                    counts.append(unique_donors(matches))
                if min(counts) >= MIN_DONORS:
                    target_pairs.add((x, y))
                    templates += 1
                    rotations += max(counts)  # Cycle the shorter list, never a donor cross-product.
                    break
    return dict(target_pairs=len(target_pairs), templates=templates, paired_rotations=rotations)


if __name__ == "__main__":
    units = inventory(Reader())
    for giver, receiver in (LUNG, LUNG[::-1]):
        print(giver, "->", receiver, capacity(units, giver, receiver))
