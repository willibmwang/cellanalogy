"""Offline sensitivity analysis for the paired preview. Never writes official scores."""

from collections import Counter, defaultdict

import numpy as np
from scipy.stats import rankdata

from alpha.episodes import SEED
from alpha.verify import require
from tools.audit_paired_plan import EPS, draw_losses
from . import paired_report, paired_score
from .mmd import gram, mmd2
from .protocol import digest
from .rank_stability import rank_stability
from .shortcut_controls import poisson_swap, stratified_b
from .worker import predict


# Separate streams for forecasts and thresholds. Neither includes the official seed.
REFERENCE_SEEDS = range(SEED + 1, SEED + 101)
CONTROL_SEEDS = range(SEED + 101, SEED + 201)
RULES = ("original", "mean_100", "exact_mean")


def expected_b_loss(b, target, sigma):
    """Exact mean empirical MMD² of a uniform, without-replacement draw from B."""
    n, m = len(b), len(target)
    require(n >= m >= 2, "Insufficient rows for reference draw")
    within = gram(b, b, sigma)
    # In an m x m Gram matrix the diagonal has weight 1/m. Each ordered
    # off-diagonal pair is uniformly distributed over distinct B row indices.
    off = (within.sum() - np.trace(within)) / (n * (n - 1))
    loss = (1 + (m - 1) * off) / m + gram(target, target, sigma).mean()
    return max(0.0, float(loss - 2 * gram(b, target, sigma).mean()))


def reference_losses(support, refs, sigma, original):
    """One row per threshold rule, then one row per seed. Both targets share the draw."""
    draws = []
    for seed in REFERENCE_SEEDS:
        draw = predict(support, "resample-b", seed)
        draws.append([mmd2(draw, d, sigma) for d in refs])
    exact = [expected_b_loss(support["B"], d, sigma) for d in refs]
    return np.vstack([original, np.mean(draws, axis=0), exact, draws])


def compare(losses, thresholds, *, original_verdicts=None):
    """Compare fixed forecasts across B thresholds. None denotes an incomplete pair."""
    valid = np.array([item is not None for item in losses])
    require(valid.size > 0, "No assigned attempts")
    distances = np.array([item if item is not None else np.zeros((2, 2)) for item in losses])
    require(distances.shape == (len(losses), 2, 2) and np.isfinite(distances).all()
            and (distances >= 0).all(), "Invalid paired distances")
    require(thresholds.shape == (len(RULES) + len(REFERENCE_SEEDS), 2)
            and np.isfinite(thresholds).all() and (thresholds >= 0).all(),
            "Invalid reference losses")
    xx, xy, yx, yy = distances.reshape(-1, 4).T
    # Keep the exact operation order and strict inequalities of the frozen grader.
    gain = (xy + yx - xx - yy) / 2
    match = valid & (gain > EPS)
    ties = valid & (abs(gain) <= EPS)
    bx, by = thresholds.T
    beats = valid[:, None] & (bx - xx[:, None] > EPS) & (by - yy[:, None] > EPS)
    passed = match[:, None] & beats
    reversed_gain = (xx + yy - xy - yx) / 2
    reverse = (valid & (reversed_gain > EPS))[:, None] & (
        (bx[:len(RULES)] - yx[:, None] > EPS) & (by[:len(RULES)] - xy[:, None] > EPS)
    )
    if original_verdicts is not None:
        require(np.array_equal(passed[:, 0], original_verdicts),
                "Original verdicts did not reproduce")
    initial, seeds = passed[:, :1], passed[:, len(RULES):]
    return dict(
        attempts=len(losses), complete=int(valid.sum()), strict=int(match.sum()),
        ties=int(ties.sum()), beats_both=int(beats[:, 0].sum()),
        passed=passed[:, :len(RULES)].sum(axis=0),
        reversed=reverse.sum(axis=0), seed_passes=seeds.sum(axis=0),
        lost_mean=int((passed[:, 0] & ~passed[:, 1]).sum()),
        gained_mean=int((~passed[:, 0] & passed[:, 1]).sum()),
        pass_to_fail=int((initial & ~seeds).sum()), fail_to_pass=int((~initial & seeds).sum()),
        seed_sensitive=int((seeds != initial).any(axis=1).sum()),
    )


def _summary(rows):
    total = sum(r["attempts"] for r in rows)
    complete = sum(r["complete"] for r in rows)
    strict = sum(r["strict"] for r in rows)
    ties = sum(r["ties"] for r in rows)
    passed = sum(r["passed"] for r in rows)
    reverse = sum(r["reversed"] for r in rows)
    seeds = sum(r["seed_passes"] for r in rows)
    lost = sum(r["pass_to_fail"] for r in rows)
    gained = sum(r["fail_to_pass"] for r in rows)
    comparisons = total * len(REFERENCE_SEEDS)
    report = dict(
        attempts=total, complete=complete, strict_matches=strict, assignment_ties=ties,
        assignment_pct_complete=100 * (strict + 0.5 * ties) / complete if complete else None,
        both_beat_original_b=sum(r["beats_both"] for r in rows),
        matched_but_lost_to_b=strict - int(passed[0]),
        pass_pct=dict(zip(RULES, (100 * passed / total).tolist())),
        reversed_pass_pct=dict(zip(RULES, (100 * reverse / total).tolist())),
        mean_100_change=dict(
            pass_to_fail=sum(r["lost_mean"] for r in rows),
            fail_to_pass=sum(r["gained_mean"] for r in rows),
            pass_delta_pp=100 * int(passed[1] - passed[0]) / total,
        ),
        exact_net_pass_pp=100 * int(passed[2] - reverse[2]) / total,
        sensitivity=dict(
            comparisons=comparisons, pass_to_fail=lost, fail_to_pass=gained,
            flip_pct=100 * (lost + gained) / comparisons,
            attempts_ever_flipped=sum(r["seed_sensitive"] for r in rows),
            mean_pass_pct=100 * float(seeds.mean()) / total,
            pass_range_pct=[100 * int(f(seeds)) / total for f in (min, max)],
        ),
    )
    if "exchanged" in rows[0]:
        report["exact_forecast_exchanges"] = sum(r["exchanged"] for r in rows)
    return report


def _by_arm(rows):
    return dict(overall=_summary(rows), arms={
        arm: _summary(group) for (arm,), group in paired_score._groups(rows, "arm").items()
    })


def _controls(arm, support, queries, refs, extras, sigma, thresholds):
    losses = defaultdict(list)
    exchanged = 0

    def add(method, forecasts):
        costs = [[mmd2(pred, d, sigma) for d in refs] for pred in forecasts]
        losses[method].append(costs)

    for seed in CONTROL_SEEDS:
        draws = stratified_b(support, seed)
        add("stratified_b", draws)
        # Same first draw in both slots must tie even when it beats both thresholds.
        add("shared_stratified_b", [draws[0], draws[0]])
        original, shuffled, is_exchange = poisson_swap(support, queries, seed)
        exchanged += int(is_exchange)
        add("poisson_abc", original)
        add("shuffled_abc", shuffled)
    results = {name: compare(costs, thresholds) for name, costs in losses.items()}
    require(results["shared_stratified_b"]["ties"] == len(CONTROL_SEEDS),
            "Identical forecasts did not tie")
    results["shuffled_abc"]["exchanged"] = exchanged

    # Reuse the exact spare-cell, unstratified B and copy-C draws in paired_score.controls.
    key = digest(support)
    pools = {"real": extras, "independent-b": [np.asarray(support["B"])] * 2}
    if arm == "human-human":
        pools["copy-c"] = [np.asarray(q["C"]) for q in queries]
    for name, sources in pools.items():
        costs = [draw_losses(pool, *refs, sigma, [key, name, i])
                 for i, pool in enumerate(sources, 1)]
        results[name] = compare(np.asarray(costs).transpose(2, 0, 1), thresholds)
    return results


def _require_stratified(controls, pairs):
    """Every assigned support needs both 100-draw B controls, even in controls-only mode."""
    counts = Counter(pair.arm for pair in pairs)
    for name in ("stratified_b", "shared_stratified_b"):
        require(name in controls and counts.keys() == controls[name]["arms"].keys(),
                "Missing mandatory Stratified B comparison")
        for arm, count in counts.items():
            result = controls[name]["arms"][arm]
            require(result["complete"] == result["attempts"] == count * 100,
                    "Incomplete Stratified B comparison")
            if name == "shared_stratified_b":
                require(result["assignment_ties"] == result["attempts"]
                        and not any(result["pass_pct"].values()),
                        "Shared Stratified B must tie and never pass")


def _separation(controls):
    """Flag arms where spare real cells fail to clear even one shortcut or reversal."""
    report = {}
    for arm, real in controls["real"]["arms"].items():
        report[arm] = {}
        for rule in RULES:
            alternatives = {"exchanged_real": real["reversed_pass_pct"][rule]}
            for name in ("independent-b", "stratified_b", "copy-c"):
                if name in controls and arm in controls[name]["arms"]:
                    alternatives[name] = controls[name]["arms"][arm]["pass_pct"][rule]
            margins = {k: real["pass_pct"][rule] - v for k, v in alternatives.items()}
            report[arm][rule] = dict(real_advantage_pp=margins, separated=min(margins.values()) > 0)
    return report


def _model_rows(trials, pairs):
    """Validate trial rosters before comparing any results against a new baseline."""
    expected = {p.number: (p.arm, p.direction, tuple(p.keys)) for p in pairs}
    require(len(expected) == len(pairs), "Duplicate pair roster")
    indexed = defaultdict(lambda: defaultdict(list))
    for trial in trials:
        for model, result in trial.items():
            rows = result["rows"]
            roster = {r["pair"]: (r["arm"], r["direction"],
                                  tuple(t["request_sha256"] for t in r["targets"])) for r in rows}
            require(len(rows) == len(expected) and roster == expected, "Wrong preview roster")
            for row in rows:
                indexed[row["pair"]][model].append(row)
    return indexed


def _model_comparison(rows, thresholds):
    distances = []
    for row in rows:
        x, y = row["targets"]
        require(np.array_equal([x["resample_b_mmd2"], y["resample_b_mmd2"]], thresholds[0]),
                "Original reference changed")
        distances.append([[x["mmd2"], x["exchanged_mmd2"]],
                          [y["exchanged_mmd2"], y["mmd2"]]] if row["valid"] else None)
    return compare(distances, thresholds, original_verdicts=[r["passed"] for r in rows])


def _ranks(models, rows):
    """Compare only eligible models, breaking no ties. Every model sees the same seeds."""
    eligible = [name for name in models if models[name]["eligible_for_rank"]]
    if not eligible:
        return
    counts = np.array([sum(np.concatenate([r["passed"], r["seed_passes"]])
                           for r in rows[name]) for name in eligible])
    ranks = rankdata(-counts, axis=0, method="min")
    for name, values in zip(eligible, ranks):
        sampled = values[len(RULES):]
        models[name]["diagnostic_rank"] = dict(
            **dict(zip(RULES, values[:len(RULES)].tolist())),
            seed_range=[int(min(sampled)), int(max(sampled))],
        )


def audit(reader, pairs, trials=None):
    """Aggregate a verified preview panel. Donor specificity requires separate rotations."""
    pairs = list(pairs)
    require(pairs, "Empty pair roster")
    card = paired_report.scorecard(trials) if trials is not None else None
    indexed = _model_rows(trials or [], pairs)
    controls, models = defaultdict(list), defaultdict(list)
    for pair, info, support, refs, extras, sigma, _, base in paired_score._examples(reader, pairs):
        thresholds = reference_losses(support, refs, sigma, base)
        queries = [ep.query() for ep in (pair.left, pair.right)]
        checks = _controls(pair.arm, support, queries, refs, extras, sigma, thresholds)
        for name, result in checks.items():
            controls[name].append(dict(arm=info["arm"], **result))
        for model, rows in indexed[pair.number].items():
            models[model].append(dict(arm=info["arm"], **_model_comparison(rows, thresholds)))

    baselines = {name: _by_arm(rows) for name, rows in controls.items()}
    _require_stratified(baselines, pairs)
    summaries = {}
    for name, entries in models.items():
        official = card["models"][name]["overall"]
        summary = _by_arm(entries)
        summary.update(eligible_for_rank=official["eligible_for_rank"], diagnostic_rank=None,
                       min_direction_validity_pct=official["min_direction_validity_pct"])
        for key in ("overall", *summary["arms"]):
            result = summary["overall"] if key == "overall" else summary["arms"][key]
            control = baselines["stratified_b"]
            ref = control["overall"] if key == "overall" else control["arms"][key]
            result["gain_over_stratified_b_pp"] = {
                k: result["pass_pct"][k] - ref["pass_pct"][k] for k in RULES
            }
        summaries[name] = summary
    _ranks(summaries, models)
    return dict(schema="paired-robustness-v2", trials=card["trials"] if card else 0,
                pairs_per_trial=len(pairs), reference_seeds=list(REFERENCE_SEEDS),
                control_seeds=list(CONTROL_SEEDS), models=summaries, controls=baselines,
                rank_stability=rank_stability(summaries) if card else None,
                donor_specific_claim="withheld", reason="unresolved_panel_selection",
                control_separation=_separation(baselines), receiver=None)
