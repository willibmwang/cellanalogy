"""Report Copy-C controls for the frozen, separate 59-pair preview."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import fmean

from evaluation.paired_score import WEIGHTS, _balanced, _examples, _groups, _outcome, controls
from evaluation.mmd import mmd2
from tools.audit_paired_plan import REPEATS


ROOT = Path(__file__).resolve().parents[1]
HUMAN = "human-human"
FIRST_EIGHT = "first-eight-c"
SHARED_COPY = "identical-first-eight-c"


def first_eight(query):
    if len(query) < 8:
        raise ValueError("Copy-C needs at least eight source cells")
    return query[:8]


def fixed_copy_rows(reader, pairs):
    for pair, info, _, refs, _, sigma, _, baseline_losses in _examples(reader, pairs):
        if pair.arm != HUMAN:
            continue
        queries = [episode.query()["C"] for episode in (pair.left, pair.right)]
        losses = [[mmd2(first_eight(query), ref, sigma) for ref in refs] for query in queries]
        yield dict(**info, control=FIRST_EIGHT, **_outcome(*losses, baseline_losses))
        yield dict(**info, control=SHARED_COPY,
                   **_outcome(losses[0], losses[0], baseline_losses))


def rates(rows):
    return {
        "pairs": len(rows),
        "task_proportional_pass_pct": 100 * fmean(row["passed"] for row in rows),
        "balanced_pass_pct": 100 * _balanced(rows, "passed"),
        "task_proportional_swapped_pass_pct": 100 * fmean(row["reversed"] for row in rows),
        "balanced_swapped_pass_pct": 100 * _balanced(rows, "reversed"),
    }


def summarize(rows, roster):
    """Keep fractional repeat means and verify every control covers its assigned pairs."""
    by_control = _groups(rows, "arm", "control")
    arms, mixed = {}, []
    for arm, expected_pairs in roster.items():
        methods = ["resample-b", "independent-b", "real"]
        if arm == HUMAN:
            methods.extend(["copy-c", FIRST_EIGHT, SHARED_COPY])
        arms[arm] = {}
        for method in methods:
            group = by_control[arm, method]
            if Counter(row["pair"] for row in group) != Counter(expected_pairs):
                raise ValueError(f"Incomplete or duplicate rows for {arm}/{method}")
            arms[arm][method] = rates(group)
            if method in ("resample-b", SHARED_COPY) and any(
                row["passed"] or row["reversed"] for row in group
            ):
                raise ValueError(f"Identical predictions passed for {arm}/{method}")
            if method == ("copy-c" if arm == HUMAN else "independent-b"):
                mixed.extend(group)

    arm_sizes = Counter(row["arm"] for row in mixed)
    total = len(mixed)
    if not total:
        raise ValueError("Empty preview")
    mixed_arms = {
        arm: _balanced(group, "passed") for (arm,), group in _groups(mixed, "arm").items()
    }
    deterministic = by_control[HUMAN, FIRST_EIGHT]
    if any(row["passed"] not in (0, 1) for row in deterministic):
        raise ValueError("Expected binary first-eight outcomes")
    return {
        "preview_pairs": total,
        "repetitions_for_sampled_controls": REPEATS,
        "first_eight_human_passes": sum(int(row["passed"]) for row in deterministic),
        "arms": arms,
        "mixed": {
            "task_proportional_pass_pct": 100 * fmean(row["passed"] for row in mixed),
            "balanced_by_arm_pair_share_pass_pct": 100 * sum(
                arm_sizes[arm] / total * rate for arm, rate in mixed_arms.items()
            ),
            "historical_balanced_50_25_25_pass_pct": 100 * sum(
                WEIGHTS[arm] * mixed_arms[arm] for arm in WEIGHTS
            ),
        },
    }


def main():
    from alpha.export import Reader
    from evaluation.paired import ARM_COUNTS, build

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, help="Verified organizer alpha-003 directory")
    parser.add_argument("--output", type=Path, help="New directory under runs/ for aggregates")
    args = parser.parse_args()
    output = args.output.resolve() if args.output else None
    if output is not None and (output.exists() or not output.is_relative_to(ROOT / "runs")):
        parser.error("--output must be a new directory under runs/")

    reader = Reader(args.release) if args.release else Reader()
    pairs = list(build(reader))
    if Counter(pair.arm for pair in pairs) != ARM_COUNTS:
        raise ValueError("Expected the original 24/23/12 preview roster")
    roster = {arm: [pair.number for pair in pairs if pair.arm == arm] for arm in ARM_COUNTS}
    original = controls(reader, pairs)
    rows = [*original["rows"], *fixed_copy_rows(reader, pairs)]
    summary = summarize(rows, roster)
    summary["arm_checks_passed"] = original["summary"]["passed"]
    result = json.dumps(summary, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.mkdir(mode=0o700, parents=True)
        (output / "summary.json").write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    main()
