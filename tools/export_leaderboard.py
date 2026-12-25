"""Publish only verified aggregate counts from the December paired pilot.

Run python3 -m tools.export_leaderboard on the organizer host. Use --check
to compare the committed results with the same sealed scorecards offline.
"""

import argparse
import json
from math import isclose
from pathlib import Path

from tools.performance_comparison import MODELS, ROOT, paired

STAGES = {"native": "alpha003-paired-preview", "modal": "alpha003-modal-open-output"}
PAIRS = {"animal-human": 24, "human-human": 23, "cross-assay": 12}
FLOOR = 95


def metrics(entry, pairs):
    """Allowlist public values and reject incomplete or contradictory counts."""
    solved = entry["solved"]
    complete = entry["valid_pairs"]
    valid = entry["valid_generations"]
    minimum = entry["min_direction_validity_pct"]
    eligible = entry["eligible_for_rank"]
    if (
        any(type(k) is not int for k in (solved, complete, valid))
        or entry["pair_attempts"] != pairs
        or entry["generations"] != 2 * pairs
        or not 0 <= solved <= complete <= pairs
        or not 2 * complete <= valid <= pairs + complete
        or sum(entry["outcomes"].values()) != 2 * pairs
        or entry["outcomes"].get("ok", 0) != valid
        or not isclose(entry["pass_pct"], 100 * solved / pairs)
        or type(minimum) not in (int, float)
        or not 0 <= minimum <= 100
        or minimum > 100 * valid / (2 * pairs) + 1e-9
        or (minimum == 100) != (valid == 2 * pairs)
        or eligible is not (minimum >= FLOOR)
    ):
        raise ValueError("Inconsistent pair counts, pass rate or coverage")
    return dict(pairs=pairs, solved=solved, score=round(100 * solved / pairs, 2),
                valid=valid, outputs=2 * pairs, complete=complete,
                eligible=eligible, minimum=round(minimum, 2))


def build(root):
    # Reuse the chart's checks for a common grader, roster, request hashes,
    # model counts, denominators, release, trial count and output policies.
    verified = {row["name"]: row for row in paired(root)}
    models = []
    for route, stage in STAGES.items():
        card = json.loads((root / stage / "scorecard.json").read_text(encoding="utf-8"))
        for slug, report in card["models"].items():
            name, provider = MODELS[slug]
            expected = verified.pop(name)
            if set(report["arms"]) != set(PAIRS):
                raise ValueError("Expected all three transfer groups")
            overall = metrics(report["overall"], sum(PAIRS.values()))
            arms = {arm: metrics(report["arms"][arm], count) for arm, count in PAIRS.items()}
            if (
                route != expected["route"]
                or any(overall[k] != expected[k] for k in ("solved", "valid", "eligible"))
                or any(overall[k] != sum(a[k] for a in arms.values())
                       for k in ("solved", "valid", "complete"))
                or overall["minimum"] != min(a["minimum"] for a in arms.values())
            ):
                raise ValueError(f"Transfer totals disagree with verified results for {name}")
            models.append(dict(name=name, provider=provider, route=route, overall=overall, arms=arms))
    if verified or len(models) != 19:
        raise ValueError("Expected both complete pilot panels")
    models.sort(key=lambda m: (-m["overall"]["solved"], m["name"].casefold()))
    return dict(date="2026-12-25", trials=1, coverageFloor=FLOOR, models=models)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "sealed")
    parser.add_argument("--output", type=Path, default=ROOT / "leaderboard/results.json")
    parser.add_argument("--check", action="store_true", help="Verify the public artifact without writing")
    args = parser.parse_args()
    text = json.dumps(build(args.root), indent=2, allow_nan=False) + "\n"
    if args.check:
        if args.output.read_text(encoding="utf-8") != text:
            parser.error("Published results differ from verified pilot totals")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
