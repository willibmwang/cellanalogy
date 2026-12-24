"""Trusted offline grader. Never expose this process or the run directory to a worker."""

from collections import Counter
import gzip
from itertools import groupby, zip_longest
import json

import pandas as pd

from alpha.build import checksum
from alpha.coverage import donor_key
from alpha.export import Reader
from .metrics import energy, metrics, validate
from .protocol import assignments, digest, direction, Episode, reserve_rows
from .runner import snapshot, source_hashes
from .worker import predict


def win(delta):
    """Positive loss reduction wins, ties count half."""
    return 0.5 if abs(delta) < 1e-12 else float(delta > 0)


def evaluate(trace, other, ref, support, baseline_loss, copy_loss, real_loss):
    width = ref.shape[1]
    row = dict(
        valid=0.0,
        win_vs_poisson_b=0.0,
        win_vs_copy=0.0,
        status="ok",
        poisson_b_energy=baseline_loss,
        copy_energy=copy_loss,
        energy=float("nan"),
        energy_on_real_subset=float("nan"),
        real_energy=float("nan"),
        elapsed_ms=trace.get("elapsed_ms"),
    )
    if other is not None:
        row["swap_pair_valid"] = 0.0
        row["swap_gain"] = row["swap_win"] = float("nan")
    try:
        pred = validate(trace.get("prediction"), width)
    except ValueError as err:
        row["status"] = trace.get("error", str(err))
        return row
    row.update(metrics(pred, ref))
    row["valid"] = 1.0
    row["gain_vs_poisson_b"] = baseline_loss - row["energy"]
    row["win_vs_poisson_b"] = win(row["gain_vs_poisson_b"])
    row["gain_vs_copy"] = copy_loss - row["energy"]
    row["win_vs_copy"] = win(row["gain_vs_copy"])
    anchors = set(map(tuple, support["B"]))
    row["copied_b_fraction"] = sum(tuple(x) in anchors for x in trace["prediction"]) / len(pred)
    if real_loss is not None:
        row["real_energy"] = real_loss
        row["energy_on_real_subset"] = row["energy"]
    if other is not None:
        try:
            swapped = validate(other.get("prediction"), width)
        except ValueError:
            return row
        row["swap_pair_valid"] = 1.0
        row["swap_gain"] = energy(swapped, ref) - row["energy"]
        row["swap_win"] = win(row["swap_gain"])
    return row


def checked_groups(cases, stream):
    def read():
        for case, line in zip_longest(cases, stream):
            if not line or not case:
                raise ValueError("Incomplete or extra prediction records")
            record = json.loads(line)
            if record["case"] != case.matched["id"]:
                raise ValueError("Wrong task or out-of-order predictions")
            yield case, record

    for _, group in groupby(read(), lambda pair: pair[0].group or pair[0].matched["id"]):
        yield list(group)


def grade(reader, manifest, stream):
    tasks = list(reader.tasks())
    extra = reserve_rows(reader, tasks)
    config = manifest["config"]
    plans = assignments(tasks, reader, config["suite"])
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    codes = {key: f"D{n:03}" for n, key in enumerate(sorted(set(donors)), 1)}
    for group in checked_groups(plans, stream):
        outputs = {row["case"]: row["outputs"] for _, row in group}
        for case, record in group:
            t = case.matched
            ep = Episode(reader, case, config["visibility"], config["context"], config["c_cells"])
            support, query = ep.support(), ep.query()
            if digest(support) != record["support_sha256"]:
                raise ValueError("Changed support packet")
            query_hash = digest(query)
            if set(record["outputs"]) != set(manifest["models"]):
                raise ValueError("Incomplete model ledger")
            ref = ep.reference()
            first = t["D"][0]
            additional = extra[first]
            real_loss = (
                energy(ep.y[additional][:, ep.dest_cols].toarray(), ref)
                if additional is not None
                else None
            )
            # Always compare with the same seeded B-only forecast, even for external runs.
            baseline_loss = energy(predict(support, "poisson-b", config["seed"]), ref)
            copy_loss = energy(predict(support, "resample-b", config["seed"]), ref)
            for method, trace in record["outputs"].items():
                if "error" not in trace and (
                    "fit_sha256" not in trace or trace.get("query_sha256") != query_hash
                ):
                    raise ValueError("Missing fit or changed query packet")
                other = outputs[case.swap][method] if case.swap is not None else None
                yield dict(
                    model=method,
                    direction=direction(t),
                    donor=codes[donors[first]],
                    target=t["target"],
                    task=record["case"],
                    **evaluate(trace, other, ref, support, baseline_loss, copy_loss, real_loss),
                )


def aggregate(frame):
    # Invalid predictions lose the paired comparison. Raw errors use valid rows only.
    keys = ["model", "direction"]
    by_target = frame.groupby(keys + ["donor", "target"]).mean(numeric_only=True)
    by_donor = by_target.groupby(level=keys + ["donor"]).mean()
    means = by_donor.groupby(level=keys).mean()
    sizes = frame.groupby(keys).agg(
        assigned=("task", "size"),
        valid_outputs=("valid", "sum"),
        real_comparisons=("real_energy", "count"),
        donors=("donor", "nunique"),
    )
    sizes["valid_outputs"] = sizes.valid_outputs.astype(int)
    return sizes.join(means).reset_index(), by_donor.reset_index()


def score_run(path, root=None):
    manifest = json.loads((path / "run.json").read_text())
    predictions = path / "predictions.jsonl.gz"
    if checksum(predictions) != manifest["predictions_sha256"]:
        raise ValueError("Prediction log changed")
    reader = Reader(root) if root else Reader()
    if manifest["manifest_sha256"] != snapshot(reader)["manifest_sha256"]:
        raise ValueError("Dataset changed. Use the recorded version.")
    with gzip.open(predictions, "rt") as stream:
        frame = pd.DataFrame(grade(reader, manifest, stream))
    if len(frame) != manifest["episodes"] * len(manifest["models"]):
        raise ValueError("Unexpected number of scores")
    report, donors = aggregate(frame)
    frame.to_csv(path / "scores.csv.gz", index=False, float_format="%.9g")
    donors.to_csv(path / "by_donor.csv", index=False, float_format="%.9g")
    report.to_csv(path / "by_direction.csv", index=False, float_format="%.9g")
    meta = dict(
        release=manifest["release"],
        config=manifest["config"],
        episodes=manifest["episodes"],
        models=manifest["models"],
        status=dict(Counter(frame.status)),
        code=source_hashes(),
        predictions_sha256=manifest["predictions_sha256"],
    )
    (path / "grading.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"Scored {len(frame):,} forecasts across {frame.direction.nunique()} directions in {path}.")
    print(report.groupby("model")[["valid", "win_vs_copy", "win_vs_poisson_b"]].mean().to_string())
    return report
