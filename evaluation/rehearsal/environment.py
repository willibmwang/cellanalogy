"""Bounded A/B-only search over count estimators. No model-provided code or raw predictions."""

from copy import deepcopy
import numpy as np

from ..metrics import energy
from ..protocol import digest

FAMILIES = ("marginal", "cell-poisson", "shrink", "poisson")
ACTIONS = tuple(f"{family}/{scope}" for family in FAMILIES for scope in ("all", "nearest"))
BUDGETS = (1, 2, 4, 8)


def blocks(support):
    sizes = support["anchor_block_sizes"]
    if len(sizes) != 3 or min(sizes) < 8 or any(len(support[k]) != sum(sizes) for k in "AB"):
        raise ValueError("Expected three complete anchor blocks")
    cuts = np.cumsum(sizes)[:-1]
    return tuple(zip(*(np.split(np.asarray(support[k], dtype=float), cuts) for k in "AB")))


def fit(groups):
    """An estimator sees only the retained blocks. Freeze A centers and B distributions."""
    return (np.log1p([a.mean(axis=0) for a, _ in groups]), tuple(b.copy() for _, b in groups))


def draw(state, action, query, seed, count=8):
    """Inference only. The query selects an A block, never an output feature or a fitted rate."""
    if action not in ACTIONS:
        raise ValueError("Unknown estimator")
    centers, receiver = state
    family, scope = action.split("/")
    if scope == "nearest":
        target = np.log1p(np.mean(query, axis=0))
        b = receiver[np.argmin(np.linalg.norm(centers - target, axis=1))]
    else:
        b = np.vstack(receiver)
    rng = np.random.default_rng(seed)
    shape = (count, b.shape[1])
    if family == "marginal":
        return b[rng.integers(len(b), size=shape), np.arange(shape[1])].astype(np.int64)
    if family == "poisson":
        return rng.poisson(b.mean(axis=0), size=shape)
    rows = b[rng.choice(len(b), count, replace=False)]
    rates = rows if family == "cell-poisson" else (rows + b.mean(axis=0)) / 2
    return rng.poisson(rates)


def make_folds(support, seed):
    groups = blocks(support)
    folds = []
    for index, (a, b) in enumerate(groups):
        retained = groups[:index] + groups[index + 1 :]
        state = fit(retained)
        folds.append((state, a, b, seed + index * 100))
    return folds


def rehearse(folds, action, repeats=3):
    """Three leave-one-anchor-out comparisons on the already visible feature panels."""
    losses, errors = [], []
    for state, query, held_b, start in folds:
        fold = []
        for k in range(repeats):
            ref = np.random.default_rng(start + k).choice(held_b, 8, replace=False)
            pred = draw(state, action, query, start + 50 + k)
            fold.append(energy(pred, ref))
            errors.append(float(np.abs((pred > 0).mean(axis=0) - (ref > 0).mean(axis=0)).mean()))
        losses.append(float(np.mean(fold)))
    return dict(loss=float(np.mean(losses)), fold_loss=losses, detection_mae=float(np.mean(errors)))


class Lab:
    """Only A/B enters this state. Each accepted probe costs one unit, including bad choices."""

    def __init__(self, support, budget=8, seed=0, feedback=True):
        if set(support) & {"C", "D", "target", "donor", "id", "reference"}:
            raise ValueError("A/B support only")
        if type(budget) is not int or not 1 <= budget <= len(ACTIONS):
            raise ValueError("Budget must be between one and eight")
        self.support = deepcopy(support)
        self.folds = make_folds(self.support, seed)
        self.budget = budget
        self.feedback = feedback
        self.history = []
        self.choice = None

    def observe(self):
        support = {k: v for k, v in self.support.items() if k != "instruction"}
        return deepcopy(
            dict(
                objective="Choose a fixed rule for the missing fourth receiver type. "
                "Probe a rule to rehearse on three rotated anchor types. Lower loss is better. "
                "Each rehearsal refits on the other two types. Commit one probed rule before the real query.",
                rules={
                    "all": "Use all receiver anchor blocks.",
                    "nearest": "Use the receiver block matching the closest giver centroid.",
                    "marginal": "Sample each feature from its empirical distribution.",
                    "cell-poisson": "Sample rates from whole rows and draw Poisson counts.",
                    "shrink": "Average sampled rates with the block mean before drawing Poisson counts.",
                    "poisson": "Draw independent Poisson counts at the mean rate.",
                },
                schema='Return {"probe": "family/scope"} or {"commit": "family/scope"}.',
                support=support,
                trials=self.history,
                feedback=self.feedback,
                remaining=self.budget - len(self.history),
                available=[
                    a
                    for a in ACTIONS
                    if self.choice is None
                    and len(self.history) < self.budget
                    and all(t["probe"] != a for t in self.history)
                ],
                committed=self.choice,
            )
        )

    def step(self, request):
        if self.choice is not None:
            raise ValueError("Commitment is final")
        if type(request) is not dict or len(request) != 1:
            raise ValueError("One action per turn")
        tried = [item["probe"] for item in self.history]
        if "commit" in request and request["commit"] in tried:
            self.choice = request["commit"]
            return {"committed": self.choice, "trace_sha256": digest(self.history)}
        if (
            "probe" not in request
            or request["probe"] not in ACTIONS
            or request["probe"] in tried
            or len(tried) >= self.budget
        ):
            raise ValueError("Probe an untried rule within budget or commit a prior rule")
        result = rehearse(self.folds, request["probe"])
        reply = dict(probe=request["probe"])
        if self.feedback:
            reply.update(result)
        self.history.append(reply)
        return deepcopy(reply)


def decision(obs):
    """Scripted policy. Try the incumbent scope first for the next family."""
    trials = obs["trials"]
    best = min(trials, key=lambda t: t.get("loss", 0)) if trials else None
    if not obs["remaining"]:
        return {"commit": best["probe"]}
    scope = best["probe"].split("/")[1] if best else "all"
    family = FAMILIES[len(trials) // 2]
    preferred = family + "/" + scope
    return {"probe": preferred if preferred in obs["available"] else obs["available"][0]}
