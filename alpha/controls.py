"""Find human-giver comparisons with identical animal anchors and hidden references."""

from collections import defaultdict, Counter
import csv
import json
from pathlib import Path

import anndata as ad

from .storage import version_of

from . import ROOT
from .episodes import MIN_DONORS

V2 = "travaglini_human"
V3 = "tabula_human"


def matched(tasks, donors):
    paired = defaultdict(lambda: defaultdict(lambda: {V2: [], V3: []}))
    for t in tasks:
        if t["giver"] in (V2, V3) and t["receiver"] in ("tabula_mouse", "tabula_lemur"):
            template = t["receiver"], tuple(t["anchors"]), t["target"]
            fixed = tuple(t["B"]), tuple(t["D"])
            paired[template][fixed][t["giver"]].append(t)
    for (animal, _, _), by_rows in paired.items():
        pairs = [(a, b) for d in by_rows.values() for a, b in zip(d[V2], d[V3])]
        # Enforce replication again on the pairs retained in this comparison.
        if (
            min(
                len({donors[p[i][role][0]] for p in pairs}) for i, role in ((0, "B"), (0, "A"), (1, "A"))
            )
            < MIN_DONORS
        ):
            continue
        for a, b in pairs:
            yield dict(receiver=animal, matched_v2=a["id"], cross_chemistry_v3=b["id"])


def export(path):
    data = ad.read_h5ad(path / "omnigenobench_alpha.h5ad", backed="r")
    try:
        with (path / "episodes.jsonl").open() as f:
            rows = list(matched(map(json.loads, f), data.obs.donor.tolist()))
    finally:
        data.file.close()
    if not rows:
        raise ValueError("No donor-supported matched controls")
    out = Path(__file__).parent / "releases" / (version_of(path) + "-lung-controls.csv")
    with out.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(Counter(row["receiver"] for row in rows))


if __name__ == "__main__":
    export((ROOT / "combined").resolve())
