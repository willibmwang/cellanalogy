"""Reproduce aggregate development tables. Keep predictions, donor rows and task IDs private."""

import argparse
import json
from pathlib import Path

import pandas as pd

from alpha.build import checksum
from alpha.controls import matched
from alpha.export import Reader
from .analysis import endpoints, read_scores, task_means, summarize
from .splits import write_folds
from .protocol import release_id
from .runner import snapshot
from .percentage import summarize as tolerance_score
from .calibration import pools, eligible, template
from .splits import identities


def release_table(path, frame):
    if set(frame.columns) & {"donor", "task", "template", "giver_donor", "prediction", "target"}:
        raise ValueError("Only release aggregates")
    frame.to_csv(path, index=False, float_format="%.9g")


def split_summary(a, folder):
    for row in pd.read_csv(folder / "folds.csv").query("phase=='test'").itertuples():
        ids = json.loads((folder / f"test-{row.fold}.json").read_text())["tasks"]
        selected = a[a.task.isin(ids)]
        if len(selected) != len(ids) * a.model.nunique():
            raise ValueError("Missing held-out task")
        for record in endpoints(selected)[1].to_dict("records"):
            yield dict(fold=row.fold, **record)


def matched_lung(a, reader):
    pairs = pd.DataFrame(matched(reader.tasks(), reader.data.obs.donor.tolist()))
    if pairs.empty:
        return
    for name, frame in a.groupby("model"):
        lookup = frame.set_index("task")
        lhs = lookup.loc[pairs.matched_v2].reset_index()
        rhs = lookup.loc[pairs.cross_chemistry_v3].reset_index()
        for key in ["donor", "target"]:
            if not lhs[key].equals(rhs[key]):
                raise ValueError("Lung control mismatch")
        d = pairs[["receiver"]].assign(donor=lhs.donor, target=lhs.target, v2=lhs.mmd2, v3=rhs.mmd2)
        for animal, g in d.groupby("receiver"):
            average = g.groupby(["donor", "target"])[["v2", "v3"]].mean().groupby(level=0).mean().mean()
            yield dict(
                model=name,
                receiver=animal,
                pairs=len(g),
                donors=g.donor.nunique(),
                travaglini_v2=average.v2,
                tabula_v3=average.v3,
                difference=average.v2 - average.v3,
            )


def audit(reader):
    obs = reader.data.obs
    tasks = list(reader.tasks())
    donors = identities(reader)
    spare = pools(reader, tasks)
    allowed = eligible(tasks, spare, donors)
    for name, subset in [
        ("all", tasks),
        (
            "animal-human",
            [
                t
                for t in tasks
                if t["track"] == "species" and reader.sources[t["receiver"]]["species"] == "Human"
            ],
        ),
    ]:
        for stage, selected in [
            ("raw", subset),
            ("spares", [t for t in subset if len(spare[t["D"][0]]) >= 8]),
            ("joint", [t for t in subset if t["id"] in allowed]),
        ]:
            yield dict(
                family=name,
                stage=stage,
                episodes=len(selected),
                templates=len({template(t) for t in selected}),
                receiver_donors=len({donors[t["B"][0]] for t in selected}),
                reference_sets=len({tuple(t["D"]) for t in selected}),
                target_labels=len({t["target"] for t in selected}),
                receiver_source_donor_targets=len(
                    {(t["receiver"], obs.donor.iat[t["D"][0]], t["target"]) for t in selected}
                ),
            )


def report(root, out):
    reader = Reader()
    data = snapshot(reader)
    controls = root / "ablations"
    card = json.loads((controls / "ablation.json").read_text())
    if (
        release_id(card) != release_id(data)
        or card["suite"] != "balanced"
        or checksum(controls / "controls.csv") != card["controls_sha256"]
        or checksum(controls / "by_seed.csv") != card["seed_table_sha256"]
    ):
        raise ValueError("Wrong ablation suite or release")
    full = root / "mmd-full"
    donor = root / "mmd-donor"
    for path, kind in [(full, "full"), (donor, "donor")]:
        manifest = json.loads((path / "grading.json").read_text())
        if (
            release_id(manifest) != release_id(data)
            or manifest["protocol"] != "mmd-v1"
            or manifest["config"]["suite"] != kind
            or manifest["scores_sha256"] != checksum(path / "scores.csv.gz")
        ):
            raise ValueError("Incompatible development run")
    out.mkdir(parents=True, exist_ok=True)
    summary = root / "mmd-summary"
    summarize([full], summary)
    for name in ["directions", "families", "overall", "noninferiority"]:
        release_table(out / f"{name}.csv", pd.read_csv(summary / f"{name}.csv"))
    direct = read_scores([full])
    release_table(out / "percentage.csv", tolerance_score(direct))
    a = task_means(direct)
    folds = root / "folds"
    write_folds(reader, folds)
    release_table(out / "folds.csv", pd.read_csv(folds / "folds.csv"))
    release_table(out / "heldout.csv", pd.DataFrame(split_summary(a, folds)))
    release_table(out / "coverage.csv", pd.DataFrame(audit(reader)))
    release_table(out / "lung.csv", pd.DataFrame(matched_lung(a, reader)))
    target_check = json.loads((full / "target_audit.json").read_text())
    if (
        target_check["predictions"] != checksum(full / "predictions.jsonl.gz")
        or target_check["table"] != checksum(full / "by_target_pair.csv")
        or target_check["protocol"] != "mmd-v1"
    ):
        raise ValueError("Unverified target pairs")
    release_table(out / "targets.csv", pd.read_csv(full / "by_target_pair.csv"))
    d = pd.read_csv(donor / "by_direction.csv")
    release_table(
        out / "donor_swap.csv",
        d[["model", "direction", "assigned", "donors", "swap_pair_valid", "swap_win", "swap_gain"]],
    )
    release_table(out / "controls.csv", pd.read_csv(controls / "controls.csv"))
    release_table(out / "controls_by_seed.csv", pd.read_csv(controls / "by_seed.csv"))
    info = dict(
        **data,
        grader="mmd-v1",
        predictions={
            p.name: json.loads((p / "run.json").read_text())["predictions_sha256"] for p in (full, donor)
        },
        files={p.name: checksum(p) for p in sorted(out.glob("*.csv"))},
    )
    (out / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--output", type=Path, default=Path("evaluation/results/mmd"))
    args = parser.parse_args()
    report(args.runs, args.output)
