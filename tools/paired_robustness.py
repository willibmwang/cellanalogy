"""Audit the paired preview offline. Print only aggregates, without writing scores."""

import argparse
import json
from pathlib import Path

from evaluation import paired_score
from evaluation.paired_robustness import RULES, audit


def synthetic():
    """Invent a borderline forecast, a perfect one, a reversal and a missing reply."""
    from evaluation.receiver_sensitivity import synthetic_demo
    from tools.mts_anshul_replay import examples

    def cells(value, n):
        return [[value] * 64 for _ in range(n)]

    b = [0, 1] * 5 + [0] + [2, 3] * 5 + [2] + [1, 4] * 5
    support = dict(A=cells(0, 11) + cells(8, 11) + cells(24, 10),
                   B=[[v] * 64 for v in b],
                   anchor_block_sizes=[11, 11, 10], output_shape=[8, 64])
    reader, pairs, perfect = examples(1, support)
    pair, = pairs
    pair.left.query = lambda: dict(C=cells(0, 16))
    pair.right.query = lambda: dict(C=cells(8, 16))
    x, y = pair.keys
    forecasts = {
        "perfect": perfect,
        "borderline": {x: {"prediction": cells(0, 4) + cells(1, 4)}, y: perfect[y]},
        "reversed": {x: perfect[y], y: perfect[x]},
        "missing": {x: perfect[x]},
    }
    trial = {name: paired_score.score(reader, pairs, preds) for name, preds in forecasts.items()}
    return dict(audit(reader, pairs, [trial]), source="synthetic", receiver=synthetic_demo())


def display(report):
    print(f"{report['source']} · pairs per trial {report['pairs_per_trial']} · "
          f"model trials {report['trials']} · sensitivity only")
    print("Pass rates and flips use all attempts. Assignment uses complete pairs with half ties.")
    print(f"{'Method':<24} {'Complete':>10} {'Assign%':>8} {'Orig%':>7} {'Mean100%':>9} "
          f"{'Exact%':>7} {'Net pp':>7} {'Flip%':>7} {'vs SB pp':>9}  Rank orig→mean (seed range)")
    for section in ("controls", "models"):
        for name, result in sorted(report[section].items()):
            s = result["overall"]
            num = f"{s['complete']}/{s['attempts']}"
            assignment = s["assignment_pct_complete"]
            acc = "—" if assignment is None else f"{assignment:.2f}"
            orig, mean, exact = (s["pass_pct"][key] for key in RULES)
            rank = "—"
            margin = "—"
            if section == "models":
                margin = f"{s['gain_over_stratified_b_pp']['mean_100']:+.2f}"
                ranks = result["diagnostic_rank"]
                rank = "unranked"
                if ranks is not None:
                    lo, hi = ranks["seed_range"]
                    rank = f"{ranks['original']}→{ranks['mean_100']} ({lo}–{hi})"
            label = "copy-c (human only)" if section == "controls" and name == "copy-c" else name
            print(f"{label:<24} {num:>10} {acc:>8} {orig:7.2f} {mean:9.2f} {exact:7.2f} "
                  f"{s['exact_net_pass_pp']:7.2f} {s['sensitivity']['flip_pct']:7.2f} "
                  f"{margin:>9}  {rank}")
    print("vs SB compares the model and Stratified B under the mean of 100 reference losses.")
    stability = report["rank_stability"]
    if stability and stability["status"] == "insufficient":
        print("Rank stability unavailable · fewer than two models meet the validity floor.")
    elif stability:
        counts = stability["pairwise"]
        print(f"Original → mean of 100 · {stability['changed_ranks']} changed ranks · "
              f"{counts['reversals']} reversals · {counts['ties_formed']} new ties · "
              f"{counts['ties_broken']} broken ties")
    swaps = report["controls"]["shuffled_abc"]["overall"]
    print(f"Anchor swap exchanged both distinct forecasts on "
          f"{swaps['exact_forecast_exchanges']}/{swaps['attempts']} attempts.")
    for arm, checks in report["control_separation"].items():
        flagged = [rule for rule in RULES if not checks[rule]["separated"]]
        if flagged:
            print(f"Review {arm} · spare real cells tied or lost to a control under "
                  + ", ".join(flagged))
    if report.get("receiver") is not None:
        receiver = report["receiver"]
        changes = [f"{k} {v['delta']:+.4f}" for k, v in receiver["by_panel_source"].items()]
        print("Synthetic receiver Δ by panel source ·", " · ".join(changes))
        print(f"Panel sign reversal {receiver['panel_sign_reversal']} · "
              f"donor-specific claim {receiver['donor_specific_claim']}")
    else:
        print("Donor-specific generalization withheld pending independent panel checks.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--synthetic", action="store_true", help="run the invented example")
    group.add_argument("--controls-only", action="store_true",
                       help="organizer only, run local controls on the frozen alpha-003 preview")
    group.add_argument("--stage", type=Path,
                       help="organizer only, replay one locked pilot or a complete native series")
    parser.add_argument("--json", action="store_true", help="include per-arm aggregates and seeds")
    args = parser.parse_args(argv)
    if args.synthetic:
        report = synthetic()
    elif args.controls_only:
        from alpha.export import Reader
        from evaluation.paired import build
        reader = Reader()
        report = dict(audit(reader, build(reader)), source="alpha-003-controls")
    else:
        from evaluation.gateway.robustness import load_verified
        report = dict(audit(*load_verified(args.stage)), source="alpha-003-locked")
    if args.json:
        print(json.dumps(report, sort_keys=True, allow_nan=False, indent=2))
    else:
        display(report)


if __name__ == "__main__":
    main()
