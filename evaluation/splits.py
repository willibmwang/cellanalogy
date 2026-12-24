"""Deterministic retrospective folds. Exclude donors in both roles before rechecking quotas."""

from collections import defaultdict
from pathlib import Path
import json
import argparse

import pandas as pd

from alpha.coverage import donor_key
from alpha.episodes import SEED, MIN_DONORS
from alpha.export import Reader
from .protocol import digest, direction, release_id
from .runner import snapshot
from .calibration import template, pools, eligible

TISSUES = {
    "lung": "lung",
    "cortex": "middle temporal gyrus",
    "adipose": "subcutaneous adipose tissue",
    "marrow": "bone marrow",
    "prostate": "prostate gland",
}
COHORTS = {"tabula": "tabula_human", "travaglini": "travaglini_human"}
FOLDS = (*TISSUES, *COHORTS, "adipose-donors")


def identities(reader):
    obs = reader.data.obs
    return [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]


def supported(tasks, donors):
    groups = defaultdict(list)
    for t in tasks:
        groups[template(t)].append(t)
    return [
        t
        for group in groups.values()
        if all(len({donors[x[k][0]] for x in group}) >= MIN_DONORS for k in "AB")
        for t in group
    ]


def roles(t, donors):
    return {donors[t[k][0]] for k in "AB"}


def partition(reader, tasks, fold):
    if fold not in FOLDS:
        raise ValueError(f"Choose one of {FOLDS}")
    donors = identities(reader)
    tissue = reader.data.obs.tissue.tolist()
    if fold in TISSUES:
        hold = {d for d, s in zip(donors, tissue) if s == TISSUES[fold]}
        test = [t for t in tasks if tissue[t["B"][0]] == TISSUES[fold]]
    else:
        # Keep animal donors on both sides of a human cohort shift where possible.
        def half(source):
            members = sorted({d for d in donors if d[0] == source}, key=lambda d: digest([SEED, d]))
            return set(members[: len(members) // 2])

        if fold in COHORTS:
            hold = half("tabula_mouse") | {d for d in donors if d[0] == COHORTS[fold]}
            test = [t for t in tasks if t["receiver"] == COHORTS[fold] and roles(t, donors) <= hold]
        else:
            hold = half("adipose_mouse") | half("adipose_human")
            test = [t for t in tasks if t["receiver"] == "adipose_human" and roles(t, donors) <= hold]
    dev = supported([t for t in tasks if roles(t, donors).isdisjoint(hold)], donors)
    test = supported(test, donors)
    if not dev or not test:
        raise ValueError("No replicated donor-disjoint split")
    if not {d for t in dev for d in roles(t, donors)}.isdisjoint(
        {d for t in test for d in roles(t, donors)}
    ):
        raise ValueError("Donor crossed fold")
    return {"dev": dev, "test": test}


def write_folds(reader, path):
    meta = snapshot(reader)
    tasks = list(reader.tasks())
    donors = identities(reader)
    spare = pools(reader, tasks)
    rows = []
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    for fold in FOLDS:
        try:
            parts = partition(reader, tasks, fold)
        except ValueError as e:
            if str(e) != "No replicated donor-disjoint split":
                raise
            rows.append(dict(fold=fold, phase="ineligible", episodes=0))
            continue
        for phase, selection in parts.items():
            ids = [t["id"] for t in selection]
            sha = digest([release_id(meta), ids])
            rows.append(
                dict(
                    fold=fold,
                    phase=phase,
                    episodes=len(ids),
                    templates=len({template(t) for t in selection}),
                    directions=len({direction(t) for t in selection}),
                    donors=len({d for t in selection for d in roles(t, donors)}),
                    receiver_donors=len({donors[t["B"][0]] for t in selection}),
                    animal_human=sum(
                        t["track"] == "species" and reader.sources[t["receiver"]]["species"] == "Human"
                        for t in selection
                    ),
                    eligible=len(eligible(selection, spare, donors)),
                    assignment_sha256=sha,
                )
            )
            (path / f"{phase}-{fold}.json").write_text(
                json.dumps(dict(**meta, tasks=ids, assignment_sha256=sha)) + "\n"
            )
    frame = pd.DataFrame(rows)
    frame.to_csv(path / "folds.csv", index=False, float_format="%.0f")
    print(frame[frame.phase != "dev"].drop(columns="assignment_sha256").to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    write_folds(Reader(), parser.parse_args().path)
