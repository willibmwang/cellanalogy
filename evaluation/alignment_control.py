"""Offline M3 order control on an already fixed, three-way-mapped gene set."""

from collections import defaultdict
from statistics import fmean

import numpy as np

from alpha.episodes import QUOTAS, SEED
from alpha.verify import require
from .feature_alignment import restore_order
from .mmd import bandwidth, mmd2
from .paired_robustness import CONTROL_SEEDS, _summary, compare, reference_losses
from .shortcut_controls import stratified_b
from .worker import predict


def _freeze(matrix, pair, tasks, plan):
    """Produce Copy-C and Stratified B forecasts before reading references."""
    a, b = plan["aligned"]
    shuffled, same_b = plan["shuffled"]
    common_a, common_b = plan["common"]
    require(b == same_b and set(a) == set(shuffled), "Changed genes in positional comparison")
    support = dict(B=matrix[list(pair.b_rows)][:, b].toarray().tolist(),
                   anchor_block_sizes=list(QUOTAS), output_shape=[8, 64])
    copies = [matrix[tasks[k]["C"][:8]][:, a].toarray() for k in pair.requests]
    forecasts = dict(
        aligned=[copies],
        shuffled=[[restore_order(c, a, shuffled) for c in copies]],
        stratified_b=[stratified_b(support, seed) for seed in CONTROL_SEEDS],
    )
    for c in copies:
        require(np.array_equal(restore_order(c, a, common_a), restore_order(c, b, common_b)),
                "Common permutation changed correspondence")
    return pair, plan, support, forecasts


def copy_control(reader, tasks, planned_pairs):
    """Descriptive only. Each pair gets one copy and 100 B-only attempts per method."""
    matrix = reader.data.X
    frozen = [_freeze(matrix, p, tasks, plan) for p, plan in planned_pairs]
    results = defaultdict(lambda: defaultdict(list))
    for pair, plan, support, forecasts in frozen:
        b, common_b = plan["aligned"][1], plan["common"][1]
        refs = [matrix[list(rows)][:, b].toarray() for rows in pair.d_rows]
        sigma = bandwidth(support["B"])
        original = predict(support, "resample-b", SEED)
        base = [mmd2(original, d, sigma) for d in refs]
        thresholds = reference_losses(support, refs, sigma, base)
        common_sigma = bandwidth(restore_order(support["B"], b, common_b))
        for name, predictions in forecasts.items():
            costs = [[[mmd2(c, d, sigma) for d in refs] for c in draw] for draw in predictions]
            if name == "aligned":
                common = [[mmd2(restore_order(c, b, common_b), restore_order(d, b, common_b),
                                common_sigma) for d in refs] for c in predictions[0]]
                require(np.allclose(common, costs[0], rtol=0, atol=1e-12),
                        "Common permutation changed loss")
            row = compare(costs, thresholds)
            row["loss"] = fmean((x[0] + y[1]) / 2 for x, y in costs)
            results[pair.giver][name].append(row)

    report = {}
    for giver, methods in results.items():
        stats = {}
        for name, rows in methods.items():
            s = _summary(rows)
            stats[name] = dict(attempts=s["attempts"], pass_pct=s["pass_pct"],
                               mean_mmd2=fmean(r["loss"] for r in rows),
                               assignment_pct=s["assignment_pct_complete"])
        report[giver] = dict(
            methods=stats, pairs=len(methods["aligned"]),
            lower_loss_when_aligned=sum(a["loss"] + 1e-12 < b["loss"] for a, b in zip(
                methods["aligned"], methods["shuffled"], strict=True)),
            common_permutation_loss_preserved=True,
        )
    return report
