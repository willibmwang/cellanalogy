"""Aggregate the fixed paired preview, keeping the original per-trial grader intact."""

from collections import Counter, defaultdict
from statistics import fmean

from alpha.verify import require
from .analysis import VALIDITY
from .calibration import MARGIN
from .paired_score import _balanced

SCHEMA = "paired-pass-v1"
TRIALS = 3


def _roster(rows):
    # The preview has two unique requests per pair. Reuse across core pairs
    # needs a different input denominator and is not supported by this report.
    roster, seen = {}, set()
    for row in rows:
        keys = tuple(t["request_sha256"] for t in row["targets"])
        require(
            row["pair"] not in roster and len(keys) == len(set(keys)) == 2 and seen.isdisjoint(keys),
            "Expected unique preview pairs and requests",
        )
        seen.update(keys)
        roster[row["pair"]] = (row["arm"], row["direction"], row["donor"], keys)
    require(roster, "No assigned pairs")
    return roster


def _metrics(attempts, shared):
    """Each entry is a (trial number, pair) tuple. No best-of selection."""
    by_arm = defaultdict(list)
    by_direction = defaultdict(list)
    targets, matched = [], []
    for trial, row in attempts:
        by_arm[row["arm"]].append(row)
        by_direction[row["arm"], row["direction"]].extend(row["targets"])
        for target in row["targets"]:
            targets.append(target)
            if (trial, target["request_sha256"]) in shared:
                matched.append(target["mmd2"])

    # Identical rotations in each trial make pooling equivalent to averaging
    # trials within a pair first. Give each arm its fraction of assigned pairs.
    balanced = sum(len(rows) * _balanced(rows, "passed") for rows in by_arm.values())
    solved = sum(int(row["passed"]) for _, row in attempts)
    valid = [t["mmd2"] for t in targets if t["valid"]]
    within = sum(t["within_10pct"] for t in targets)
    coverage = min(fmean(t["valid"] for t in group) for group in by_direction.values())
    return dict(
        pair_attempts=len(attempts),
        valid_pairs=sum(row["valid"] for _, row in attempts),
        solved=solved,
        pass_pct=100 * solved / len(attempts),
        donor_balanced_pass_pct=100 * balanced / len(attempts),
        generations=len(targets),
        valid_generations=len(valid),
        validity_pct=100 * len(valid) / len(targets),
        outcomes=dict(Counter(t["status"] for t in targets)),
        mean_mmd2_valid=fmean(valid) if valid else None,
        shared_valid_generations=len(matched),
        mean_mmd2_shared=fmean(matched) if matched else None,
        within_10pct=within,
        within_10pct_rate=100 * within / len(targets),
        min_direction_validity_pct=100 * coverage,
        eligible_for_rank=coverage >= VALIDITY,
    )


def scorecard(trials):
    """Summarize verified grader outputs, one pilot trial or three independent runs."""
    require(len(trials) in (1, TRIALS) and trials[0], "Expected one pilot or three trials")
    models = sorted(trials[0])
    first = trials[0][models[0]]["rows"]
    roster = _roster(first)
    attempts = defaultdict(list)
    shared = set()
    for index, trial in enumerate(trials):
        require(sorted(trial) == models, "Different model panels")
        valid_sets = []
        for name in models:
            rows = trial[name]["rows"]
            require(_roster(rows) == roster, "Different pair rosters")
            attempts[name].extend((index, row) for row in rows)
            valid_sets.append({
                t["request_sha256"] for row in rows for t in row["targets"] if t["valid"]
            })
        shared.update((index, key) for key in set.intersection(*valid_sets))

    arms = sorted({row["arm"] for row in first})
    results = {}
    for name, records in attempts.items():
        results[name] = dict(
            overall=_metrics(records, shared),
            arms={
                arm: _metrics([(i, r) for i, r in records if r["arm"] == arm], shared)
                for arm in arms
            },
            trial_pass_pct=[
                100 * fmean(row["passed"] for row in trial[name]["rows"]) for trial in trials
            ],
        )
    return dict(
        schema=SCHEMA,
        design="single-trial pilot" if len(trials) == 1 else "three-trial evaluation",
        trials=len(trials),
        pairs_per_trial=len(roster),
        primary_metric="pass_pct",
        real_redraw_margin=MARGIN,
        direction_validity_floor=VALIDITY,
        models=results,
    )


def display(report):
    print(report["design"], "·", report["pairs_per_trial"], "pairs per trial")
    for model, result in sorted(
        report["models"].items(), key=lambda item: -item[1]["overall"]["pass_pct"]
    ):
        s = result["overall"]
        loss = s["mean_mmd2_valid"]
        print(
            model,
            f"pass {s['solved']}/{s['pair_attempts']} ({s['pass_pct']:.2f}%)",
            f"donor-balanced {s['donor_balanced_pass_pct']:.2f}%",
            f"valid {s['valid_generations']}/{s['generations']} ({s['validity_pct']:.2f}%)",
            f"mean MMD² {loss:.6f}" if loss is not None else "mean MMD² unavailable",
            f"within 10% {s['within_10pct']}/{s['generations']} ({s['within_10pct_rate']:.2f}%)",
            "rank eligible" if s["eligible_for_rank"] else "unranked",
        )
