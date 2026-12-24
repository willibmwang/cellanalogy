"""Four-probe v2 practice. The action space is unchanged from the energy pilot."""

from copy import deepcopy

import numpy as np
from scipy.spatial.distance import pdist

from ..mmd import bandwidth, mmd2
from ..protocol import digest
from .environment import ACTIONS, Lab, blocks, decision, draw, fit

CONDITIONS = ("blind", "distribution", "specificity")
BUDGET = 4
CHECKPOINTS = (1, 2, 4)
QUERY_WEIGHT = 0.5


def split_anchors(groups, seed):
    """Each anchor supplies five fit rows and five disjoint diagnostic rows on each side."""
    rng = np.random.default_rng(seed)
    retained, held = [], []
    for a, b in groups:
        if len(a) != len(b) or len(a) < 10:
            raise ValueError("Need at least ten cells per anchor on each side")
        # Reuse the permutation on both sides to preserve paired modality rows.
        idx = rng.permutation(len(a))[:10]
        retained.append((a[idx[:5]], b[idx[:5]]))
        held.append((a[idx[5:]], b[idx[5:]]))
    return retained, held


def specificity(split, action, sigma, seed):
    """Mean of swapped minus matched assignment costs over the three unordered anchor pairs."""
    retained, held = split
    state = fit(retained)
    # Common random numbers make a C-blind rule exactly neutral.
    predictions = [draw(state, action, a, seed, count=5) for a, _ in held]
    costs = np.array([[mmd2(p, b, sigma) for _, b in held] for p in predictions])
    gain = float(costs[~np.eye(3, dtype=bool)].mean() - costs.diagonal().mean())
    return 0.0 if abs(gain) <= 1e-12 else gain


def spread(x):
    return pdist(np.log1p(x)).mean() / np.sqrt(x.shape[1])


def feedback(folds, split, action, sigma, seed):
    losses, detection, diversity = [], [], []
    for state, query, held_b, start in folds:
        fold = []
        for k in range(3):
            ref = np.random.default_rng(start + k).choice(held_b, 8, replace=False)
            pred = draw(state, action, query, start + 50 + k)
            fold.append(mmd2(pred, ref, sigma))
            detection.append(np.abs((pred > 0).mean(axis=0) - (ref > 0).mean(axis=0)).mean())
            diversity.append(abs(spread(pred) - spread(ref)))
        losses.append(float(np.mean(fold)))
    return dict(
        mmd2=float(np.mean(losses)),
        fold_mmd2=losses,
        detection_mae=float(np.mean(detection)),
        spread_error=float(np.mean(diversity)),
        query_gain=specificity(split, action, sigma, seed + 1001),
    )


def decide(view):
    """Hold the candidate set fixed. Feedback can change the next scope and the incumbent."""
    trials = [
        dict(probe=t["probe"], loss=t.get("mmd2", 0) - QUERY_WEIGHT * t.get("query_gain", 0))
        for t in view["trials"]
    ]
    request = decision(dict(view, trials=trials))
    if trials and "probe" in request:
        request["incumbent"] = min(trials, key=lambda t: t["loss"])["probe"]
    return request


def validate(request, tried):
    if type(request) is not dict:
        raise ValueError("Expected a JSON action")
    if len(tried) == BUDGET:
        if set(request) != {"commit"} or request["commit"] not in tried:
            raise ValueError("Commit exactly one tried choice")
        return
    keys = {"probe", "incumbent"} if tried else {"probe"}
    if set(request) != keys or request["probe"] not in ACTIONS or request["probe"] in tried:
        raise ValueError("Expected a fresh probe with the required fields")
    if tried and request["incumbent"] not in tried:
        raise ValueError("Incumbent must have been tried before this probe")


def checkpoints(record):
    history = record["history"]
    if len(history) != BUDGET or digest(history) != record["trace_sha256"]:
        raise ValueError("Invalid trial count or trace")
    tried = []
    for trial in history:
        validate({k: trial[k] for k in ("probe", "incumbent") if k in trial}, tried)
        tried.append(trial["probe"])
    validate({"commit": record["committed"]}, tried)
    return {k: record["committed"] if k == BUDGET else history[k]["incumbent"] for k in CHECKPOINTS}


def play(support, seed, policy=decide):
    """Three independent histories share deterministic host computations, never agent state."""
    allowed = {
        "A",
        "B",
        "anchor_block_sizes",
        "giver",
        "receiver",
        "output_shape",
        "track",
        "tissue",
        "paired_anchors",
        "instruction",
    }
    if not {"A", "B", "anchor_block_sizes"} <= set(support) <= allowed:
        raise ValueError("Expected an A/B support packet")
    cache = {}
    sigma = bandwidth(support["B"])
    split = split_anchors(blocks(support), seed + 1000)
    results = {}
    for mode in CONDITIONS:
        lab = Lab(support, BUDGET, seed, mode)
        for turn in range(BUDGET + 1):
            view = lab.observe()
            view["objective"] = (
                "Choose one rule to minimize hidden MMD² for a fourth receiver type using its giver "
                "query. Four trials, then commit before seeing the query. Distribution feedback "
                "averages MMD² across three held-out anchor types, lower is better. Specificity "
                "adds query_gain on disjoint 5/5 splits of known types, higher means the predicted "
                "sets better match the right queries than exchanged ones. Blind hides all scores."
            )
            if not turn:
                view["schema"] = 'Return {"probe":"family/scope"} from available.'
            elif turn < BUDGET:
                view["schema"] = (
                    'Return {"probe":"family/scope","incumbent":"family/scope"}. '
                    "Probe an available rule. Name the best previously tried rule as incumbent."
                )
            else:
                view["schema"] = 'Return {"commit":"family/scope"} for your best tried rule.'
            request = policy(view)
            validate(request, [t["probe"] for t in lab.history])
            if turn == BUDGET:
                results[mode] = dict(
                    history=lab.history, committed=request["commit"], trace_sha256=digest(lab.history)
                )
                break
            action = request["probe"]
            if action not in cache:
                cache[action] = feedback(lab.folds, split, action, sigma, seed)
            trial = deepcopy(request)
            if mode != "blind":
                trial.update(cache[action])
                if mode == "distribution":
                    del trial["query_gain"]
            lab.history.append(trial)
    return results
