"""Private grading and offline controls for the reconstructed paired development preview.

Use only with the verified roster from evaluation.paired.build. Public summaries contain
aggregates. Keep rows (including task and donor joins) on the organizer host.
"""

from collections import defaultdict
from statistics import fmean

import numpy as np
from scipy.stats import rankdata

from alpha.coverage import donor_key
from alpha.episodes import SEED
from alpha.verify import require
from tools.audit_paired_plan import EPS, REPEATS, criteria, draw_losses
from .analysis import VALIDITY
from .calibration import MARGIN, draw_indices, pools
from .metrics import validate
from .mmd import bandwidth, mmd2, real_redraws
from .protocol import digest
from .worker import predict

WEIGHTS = {"animal-human": 0.50, "human-human": 0.25, "cross-assay": 0.25}


def _examples(reader, pairs):
    # Exclude every row used in the development release, including non-preview episodes.
    spare = pools(reader, list(reader.tasks()))
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    codes = {key: i for i, key in enumerate(sorted(set(donors)))}
    for pair in pairs:
        episodes = (pair.left, pair.right)
        a, b = (ep.case.matched for ep in episodes)
        support = pair.left.support()
        require(pair.arm in WEIGHTS and support == pair.right.support(), "Invalid paired support")
        require(a["B"] == b["B"] and a["target"] != b["target"], "Unmatched targets")
        info = dict(
            pair=pair.number, arm=pair.arm, direction=pair.direction, donor=codes[donors[a["B"][0]]]
        )
        extras = []
        for ep in episodes:
            indices = spare[ep.case.matched["D"][0]]
            require(len(indices) >= 8, "Preview needs spare cells for both targets")
            extras.append(ep.y[indices][:, ep.dest_cols].toarray())
        refs = [ep.reference() for ep in episodes]
        sigma = bandwidth(support["B"])
        baseline = predict(support, "resample-b", SEED)
        base_losses = [mmd2(baseline, d, sigma) for d in refs]
        yield pair, info, support, refs, extras, sigma, baseline, base_losses


def _outcome(x, y, base):
    """x and y each hold two losses, against D1 and D2. Average only after testing each draw."""
    if x is None or y is None:
        return dict(
            match=0.0, assignment=0.0, both=0.0, passed=0.0, reversed=0.0, assignment_gain=None
        )
    results = criteria(*x, *y, *base)
    gain = (x[1] + y[0] - x[0] - y[1]) / 2
    results["assignment"] = results["match"] + 0.5 * np.mean(np.abs(gain) <= EPS)
    results["assignment_gain"] = np.mean(gain)
    return {k: float(v) for k, v in results.items()}


def _groups(rows, *fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in fields)].append(row)
    return groups


def _balanced(rows, field):
    """Average one selected contrast per direction over rotations, donors and directions."""
    directions = defaultdict(list)
    for (direction, _), donor in _groups(rows, "direction", "donor").items():
        # On the request-level scorecard each target gets equal weight within its donor.
        targets = defaultdict(list)
        for row in donor:
            if row[field] is not None:
                targets[row.get("target")].append(row[field])
        if targets:
            directions[direction].append(fmean(fmean(v) for v in targets.values()))
    return fmean(fmean(v) for v in directions.values()) if directions else None


def _rates(rows):
    return dict(
        pairs=len(rows),
        donors=len({r["donor"] for r in rows}),
        directions=len({r["direction"] for r in rows}),
        assignment_pct=100 * _balanced(rows, "assignment"),
        strict_match_pct=100 * _balanced(rows, "match"),
        both_win_pct=100 * _balanced(rows, "both"),
        pass_pct=100 * _balanced(rows, "passed"),
        reversed_pass_pct=100 * _balanced(rows, "reversed"),
    )


def _summary(rows):
    forecasts = [
        dict(t, direction=r["direction"], donor=r["donor"]) for r in rows for t in r["targets"]
    ]
    valid = [t for t in forecasts if t["valid"]]
    return dict(
        **_rates(rows),
        solved=sum(int(r["passed"]) for r in rows),
        valid_pairs=sum(r["valid"] for r in rows),
        inputs=len(forecasts),
        valid_inputs=len(valid),
        mmd2=_balanced(valid, "mmd2"),
        real_mmd2_on_valid=_balanced(valid, "real_mmd2"),
        resample_b_mmd2_on_valid=_balanced(valid, "resample_b_mmd2"),
        within_10pct=sum(t["within_10pct"] for t in forecasts),
        within_10pct_rate=100 * _balanced(forecasts, "within_10pct"),
    )


def _margin(rows):
    """Descriptive receiver-donor sensitivity only. All preview directions have <6 donors."""
    if not all(r["valid"] for r in rows):
        return dict(decision="incomplete", delta=None, loo_min=None, loo_max=None)
    deltas = []
    for donor in _groups(rows, "donor").values():
        targets = [t for r in donor for t in r["targets"]]
        deltas.append(
            fmean(
                fmean(t["mmd2"] - (1 + MARGIN) * t["real_mmd2"] for t in group)
                for group in _groups(targets, "target").values()
            )
        )
    loo = [fmean(deltas[:i] + deltas[i + 1 :]) for i in range(len(deltas)) if len(deltas) > 1]
    return dict(
        decision="descriptive",
        delta=fmean(deltas),
        loo_min=min(loo, default=None),
        loo_max=max(loo, default=None),
    )


def _decode(trace):
    if isinstance(trace, dict):
        if trace.keys() == {"error"} and isinstance(trace["error"], str):
            return None, trace["error"]
        if trace.keys() == {"prediction"}:
            try:
                return validate(trace["prediction"], 64), "ok"
            except ValueError:
                pass
    return None, "invalid"


def score(reader, pairs, predictions):
    """Score one locked model run. Failures count as misses, with no raw MMD²."""
    pairs = list(pairs)
    keys = [k for pair in pairs for k in pair.keys]
    require(keys and len(keys) == len(set(keys)) == 2 * len(pairs), "Invalid preview keys")
    require(set(predictions) <= set(keys), "Unknown request digest")
    rows = []
    for pair, info, _, refs, extras, sigma, _, base in _examples(reader, pairs):
        targets, distances = [], []
        for i, (key, ep) in enumerate(zip(pair.keys, (pair.left, pair.right), strict=True)):
            task = ep.case.matched
            idx = draw_indices(len(extras[i]), task["D"][0])
            real = float(real_redraws(extras[i], refs[i], idx, sigma).mean())
            pred, status = _decode(predictions.get(key, {"error": "missing"}))
            losses = None if pred is None else [mmd2(pred, d, sigma) for d in refs]
            distances.append(losses)
            gain = None if losses is None else base[i] - losses[i]
            targets.append(
                dict(
                    request_sha256=key,
                    target=task["target"],
                    status=status,
                    valid=losses is not None,
                    mmd2=None if losses is None else losses[i],
                    exchanged_mmd2=None if losses is None else losses[1 - i],
                    resample_b_mmd2=base[i],
                    gain=gain,
                    beats_b=gain is not None and gain > EPS,
                    real_mmd2=real,
                    real_draws=len(idx),
                    within_10pct=losses is not None and losses[i] <= (1 + MARGIN) * real,
                )
            )
        rows.append(
            dict(
                **info,
                targets=targets,
                valid=all(t["valid"] for t in targets),
                **_outcome(*distances, base),
            )
        )

    arms = {arm: _summary(group) for (arm,), group in _groups(rows, "arm").items()}
    directions = [
        dict(arm=a, direction=d, margin=_margin(group), **_summary(group))
        for (a, d), group in _groups(rows, "arm", "direction").items()
    ]
    complete = arms.keys() == WEIGHTS.keys()
    for arm, summary in arms.items():
        summary["eligible_for_rank"] = all(
            d["valid_inputs"] >= VALIDITY * d["inputs"] for d in directions if d["arm"] == arm
        )
    eligible = complete and all(summary["eligible_for_rank"] for summary in arms.values())
    weighted = sum(w * arms[a]["pass_pct"] for a, w in WEIGHTS.items()) if complete else None
    summary = dict(
        pairs=len(rows),
        solved=sum(g["solved"] for g in arms.values()),
        valid_pairs=sum(g["valid_pairs"] for g in arms.values()),
        inputs=len(keys),
        valid_inputs=sum(g["valid_inputs"] for g in arms.values()),
        eligible_for_rank=eligible,
        weighted_pass_pct=weighted,
        weights=WEIGHTS.copy(),
        arms=arms,
        directions=directions,
    )
    return dict(summary=summary, rows=rows)


def add_ranks(scores):
    """Rank one frozen roster in place. Invalid targets and ineligible arms get no rank."""
    rankings = defaultdict(list)
    roster = None
    for result in scores.values():
        observed = set()
        for row in result["rows"]:
            for target in row["targets"]:
                key = target["request_sha256"]
                require(key not in observed, "Repeated grading input")
                observed.add(key)
                target["rank"] = None
                if target["valid"]:
                    rankings[("input", key)].append(target)
        require(roster is None or observed == roster, "Different grading inputs")
        roster = observed
        for arm, summary in result["summary"]["arms"].items():
            summary["rank"] = None
            if summary["eligible_for_rank"]:
                rankings[("arm", arm)].append(summary)
    for records in rankings.values():
        ranks = rankdata([r["mmd2"] for r in records], method="average")
        for record, rank in zip(records, ranks, strict=True):
            record["rank"] = float(rank)


def controls(reader, pairs):
    """Compare matched controls offline. Hide true targets and real draws from all workers."""
    rows = []
    for pair, info, support, refs, extras, sigma, baseline, base in _examples(reader, pairs):
        key = digest(support)
        queries = [ep.query()["C"] for ep in (pair.left, pair.right)]

        def fixed(name, values):
            losses = [[mmd2(z, d, sigma) for d in refs] for z in values]
            rows.append(dict(**info, control=name, **_outcome(*losses, base)))

        def repeated(name, values):
            losses = [draw_losses(x, *refs, sigma, [key, name, i]) for i, x in enumerate(values, 1)]
            rows.append(dict(**info, control=name, **_outcome(*losses, base)))

        fixed("resample-b", [baseline, baseline])
        repeated("independent-b", [np.asarray(support["B"])] * 2)
        repeated("real", extras)
        if pair.arm == "human-human":
            repeated("copy-c", [np.asarray(c) for c in queries])
        # Swap the two equal 11-cell anchor blocks, leaving the third intact.
        a = support["A"]
        for name, anchors in [("poisson-abc", a), ("shuffled-abc", a[11:22] + a[:11] + a[22:])]:
            fixed(
                name, [predict(dict(support, A=anchors, C=c), "poisson-abc", SEED) for c in queries]
            )

    arms = {}
    for (arm, name), group in _groups(rows, "arm", "control").items():
        arms.setdefault(arm, {})[name] = _rates(group)
    complete = arms.keys() == WEIGHTS.keys()
    passed = complete and all(
        group["resample-b"]["pass_pct"] == 0
        and group["real"]["pass_pct"]
        > max(group["independent-b"]["pass_pct"], group["real"]["reversed_pass_pct"])
        for group in arms.values()
    )
    shortcut = (
        sum(
            w * arms[a]["copy-c" if a == "human-human" else "independent-b"]["pass_pct"]
            for a, w in WEIGHTS.items()
        )
        if complete
        else None
    )
    return dict(
        summary=dict(
            passed=passed,
            repetitions=REPEATS,
            weighted_shortcut_pct=shortcut,
            arms=arms,
        ),
        rows=rows,
    )
