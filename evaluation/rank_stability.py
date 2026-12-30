"""Compare the frozen B draw with the 100-draw mean on the same eligible panel."""

from itertools import combinations
from math import sqrt


def _contrast(model):
    ranks = model.get("diagnostic_rank") or {}
    gains = model.get("overall", {}).get("gain_over_stratified_b_pp") or {}
    rules = ("original", "mean_100")
    for rule in rules:
        # SciPy may serialize competition ranks as integral floats.
        rank = ranks.get(rule)
        if type(rank) not in (int, float) or rank < 1 or rank % 1:
            raise ValueError("Expected positive integer diagnostic ranks")
        if type(gains.get(rule)) not in (int, float) or not -100 <= gains[rule] <= 100:
            raise ValueError("Expected both stratified B margins in percentage points")
    original, mean = (int(ranks[key]) for key in rules)
    return dict(
        original_rank=original, mean_100_rank=mean, rank_shift=mean - original,
        gain_over_stratified_b_pp={key: gains[key] for key in rules},
    )


def rank_stability(models):
    """Summarize changes in the competition ranks produced by paired_robustness._ranks.

    A negative shift means a model moved up. Each unordered pair contributes to
    exactly one count. Kendall's tau-b is undefined when either ordering is flat.
    """
    panel = {name: _contrast(m) for name, m in models.items() if m["eligible_for_rank"]}
    n = len(panel)
    pairs = dict(total=n * (n - 1) // 2, concordant=0, reversals=0,
                 ties_formed=0, ties_broken=0, ties_both=0)
    for a, b in combinations(panel.values(), 2):
        before = a["original_rank"] - b["original_rank"]
        after = a["mean_100_rank"] - b["mean_100_rank"]
        if before == 0:
            pairs["ties_both" if after == 0 else "ties_broken"] += 1
        elif after == 0:
            pairs["ties_formed"] += 1
        else:
            pairs["concordant" if before * after > 0 else "reversals"] += 1

    # Each factor counts pairs distinguishable under one of the two rules.
    strict = pairs["concordant"] + pairs["reversals"]
    denominator = sqrt((strict + pairs["ties_formed"]) * (strict + pairs["ties_broken"]))
    shifts = [abs(m["rank_shift"]) for m in panel.values()]
    return dict(
        status="ok" if n >= 2 else "insufficient",
        eligible_models=n, excluded_models=len(models) - n,
        changed_ranks=sum(s > 0 for s in shifts), max_abs_rank_shift=max(shifts, default=0),
        pairwise=pairs,
        kendall_tau_b=(pairs["concordant"] - pairs["reversals"]) / denominator
        if denominator else None,
        models=panel,
    )
