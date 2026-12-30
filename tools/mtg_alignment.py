"""M3 preflight on verified M1 cortex supports. Print aggregates before any new inference."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from alpha import ROOT
from alpha.sources.mtg import RDS
from alpha.verify import require
from evaluation.feature_alignment import Alignment, CONDITIONS, GIVERS, HUMAN, MTG, STATES, VERSION
from tools.mts_minjun_cortex import match_cortex_pairs
from tools.mts_minjun_index import verified_cortex


def _summarize(rows):
    def describe(key):
        values = [r[key] for r in rows if r[key] is not None]
        if not values:
            return None
        return dict(min=min(values), median=median(values), max=max(values))

    return dict(
        supports=len(rows),
        native={k: describe(k) for k in ("shared", "shared_fraction", "same_index", "jaccard",
                                          "casefold_symbol_overlap")},
        native_feature_counts={
            side: {key: sum(r[side][key] for r in rows) for key in STATES}
            for side in ("giver", "receiver")
        },
    )


def investigate(reader, tasks, matches, seed=11, *, run_control=False):
    """Plan from distinct ordered supports. Only the optional control reads C and D."""
    require(matches, "No matched M1 cortex comparisons")
    alignment = Alignment(reader.data.var)
    cache, supported, preserved = {}, [], []
    directions = defaultdict(list)
    receiver_panels = {}

    def inspect(pair):
        task = tasks[pair.requests[0]]
        require(task["giver"] == pair.giver and task["receiver"] == HUMAN
                and tuple(task["B"]) == pair.b_rows, "Changed M1 support")
        key = pair.giver, tuple(task["A"]), pair.b_rows
        if key not in cache:
            a, b = (reader.panel(task, side, 64)[2] for side in (0, 1))
            overlap = alignment.overlap(pair.giver, a, HUMAN, b)
            directions[pair.giver].append(overlap)
            plan = alignment.plan(reader, task, seed)
            if plan is not None:
                require(plan["native"] == (tuple(a), tuple(b)), "Native columns changed")
                aligned = alignment.overlap(pair.giver, plan["aligned"][0], HUMAN, plan["aligned"][1])
                require(aligned["same_index"] == 64, "Expected 64 ordered one-to-one mappings")
            cache[key] = plan
        return cache[key]

    for left, right in matches:
        require((left.giver, right.giver) == GIVERS and left.receiver_key() == right.receiver_key(),
                "Expected a verified M1 receiver match")
        first, second = inspect(left), inspect(right)
        if first is None or second is None:
            continue
        require(all(first[c][1] == second[c][1] for c in CONDITIONS),
                "Animal sources must use identical ordered human columns")
        supported.extend((left, right))
        fixed_b = first["native"][1] == first["aligned"][1]
        receiver_panels[left.b_rows] = fixed_b
        if fixed_b:
            preserved.extend((left, right))

    # Exclusions can remove the last donor supporting a contrast. Apply M1's
    # same three-donor rule separately to the aligned and fixed-receiver subsets.
    retained = match_cortex_pairs(supported)
    fixed = match_cortex_pairs(preserved)
    report = dict(
        version=VERSION, seed=seed, conditions=list(CONDITIONS),
        author_ortholog_sha256=RDS["orthologous_genes.RDS"],
        release_mapping_sha256=alignment.mapping_sha256,
        source_counts={s: alignment.source_counts[s] for s in MTG},
        three_way_genes=alignment.eligible,
        native_by_giver={g: _summarize(directions[g]) for g in GIVERS},
        m1_comparisons=len(matches),
        excluded_insufficient_mapping=len(matches) - len(supported) // 2,
        excluded_donor_floor=len(supported) // 2 - len(retained),
        retained_comparisons=len(retained), retained_source_pairs=2 * len(retained),
        distinct_receiver_supports=len(receiver_panels),
        unchanged_receiver_supports=sum(receiver_panels.values()),
        fixed_receiver_comparisons_before_donor_floor=len(preserved) // 2,
        fixed_receiver_comparisons=len(fixed),
        provider_requests=0, donor_specific_claim="withheld",
    )
    if run_control:
        from evaluation.alignment_control import copy_control
        planned = [(pair, inspect(pair)) for comparison in retained for pair in comparison]
        report["copy_control"] = copy_control(reader, tasks, planned)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True, help="verified paired development index")
    parser.add_argument("--aliases", type=Path, help="same verified alias list used for M1")
    parser.add_argument("--copy-control", action="store_true",
                        help="score the local positional shortcut after freezing the panels")
    args = parser.parse_args()
    reader, tasks, matches, _, _ = verified_cortex(ROOT / "combined", args.index, args.aliases)
    report = investigate(reader, tasks, matches, run_control=args.copy_control)
    print(json.dumps(dict(report, release="alpha-003"), indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
