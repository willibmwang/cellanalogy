"""Recheck quotas, roles, modalities and donor replication on the assembled rows."""

from collections import defaultdict
from .episodes import QUOTAS, MIN_DONORS


def require(test, description):
    if not test:
        raise ValueError(description)


def verify(data, tasks):
    rows = list(
        zip(*(data.obs[k].tolist() for k in ["source", "donor", "unit", "cell_type", "partition"]))
    )
    seen = set()
    support = defaultdict(lambda: (set(), set()))
    counts = defaultdict(int)
    groups = defaultdict(set)
    targets = defaultdict(set)
    refs = set()
    for t in tasks:
        require(t["id"] not in seen, "Repeated task ID")
        seen.add(t["id"])
        a, b, c, d = [t[k] for k in "ABCD"]
        require([len(x) for x in (a, b, c, d)] == [32, 32, 16, 8], "Incorrect cell budget")
        require(all(0 <= j < len(rows) for j in a + b + c + d), "Invalid row index")
        require(len(set(t["anchors"] + [t["target"]])) == 4, "Type overlap")
        paired = t["track"] == "modality"
        require(len(set(a + b + c + d)) == (56 if paired else 88), "Cell overlap")
        if paired:
            require(a == b and len(set(t["modalities"])) == 2, "Unpaired anchor rows")
            for mod in t["modalities"]:
                if mod != "rna":
                    require(mod in data.obsm and data.obs["has_" + mod].iat[a[0]], "Missing modality")
        else:
            require(t["giver"] != t["receiver"] and t["modalities"] == ["rna", "rna"], "Bad domains")
        anchor_labels = [x for x, n in zip(t["anchors"], QUOTAS) for _ in range(n)]
        direction = " -> ".join(
            [t[k] + "/" + mod for k, mod in zip(["giver", "receiver"], t["modalities"])]
        )
        key = direction, tuple(t["anchors"]), t["target"]
        for i, (indices, domain) in enumerate([(a + c, t["giver"]), (b + d, t["receiver"])]):
            unit = rows[indices[0]][:3]
            require(unit[0] == domain, "Wrong source")
            for j, index in enumerate(indices):
                label = anchor_labels[j] if j < 32 else t["target"]
                part = "reference" if i == 1 and j >= 32 else "context"
                require(rows[index] == unit + (label, part), "Donor, type, batch or partition mismatch")
            support[key][i].add(unit[1])
        counts[direction] += 1
        targets[direction].add(t["target"])
        groups[direction].add((unit[1], t["target"]))
        refs.add((unit[0], unit[1], t["target"]))
    require(
        seen and all(len(s) >= MIN_DONORS for pair in support.values() for s in pair),
        "Each direction and template needs three different donors per side",
    )
    summary = {}
    for k in sorted(counts):
        pair_sets = [v for key, v in support.items() if key[0] == k]
        summary[k] = dict(
            episodes=counts[k],
            target_types=len(targets[k]),
            receiver_donor_targets=len(groups[k]),
            templates=len(pair_sets),
            minimum_donors_per_side=min(len(s) for pair in pair_sets for s in pair),
        )
    return dict(episodes=len(seen), directions=summary, receiver_source_donor_targets=len(refs))
