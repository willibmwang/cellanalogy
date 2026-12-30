"""Descriptive M2 receiver and target exchange audit. Use verified organizer joins only.

Supply one method and stratum per call. Include every planned comparison, even
if it has no usable forecasts. The private key binds split, fixed A/C queries,
ordered receiver comparison, configuration and repeat across panel choices.
Verify locks and canonical donor aliases upstream. Only aggregates leave here.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import fmean

from .metrics import validate
from .mmd import bandwidth, mmd2


ROLES = ("intended", "alternate", "third")


@dataclass(frozen=True)
class LockedPair:
    """Two ordered matrices with their original column and target identities."""

    case: str
    source: str  # donor whose B selected the panel
    receiver: str
    features: tuple[str, ...]
    targets: tuple[str, str]
    matrices: tuple  # X, Y. Forecasts are decoded JSON lists.


@dataclass(frozen=True)
class PanelRun:
    B: list  # intended receiver's 32 rows, packaged in reference column order
    references: LockedPair
    matched: LockedPair | None
    swapped: LockedPair | None


@dataclass(frozen=True)
class Comparison:
    key: str
    intended: str
    alternate: str
    third: str  # independent panel source, neither receiver under comparison
    runs: tuple[PanelRun, ...]


def _distinct(ids, count):
    return (len(ids) == count and all(isinstance(i, str) and i.strip() for i in ids)
            and len(set(ids)) == count)


def _loss_changes(case, run):
    ref = run.references
    if (ref.case != case.key or ref.receiver != case.intended or
            not _distinct(ref.features, 64) or not _distinct(ref.targets, 2)):
        raise ValueError("Invalid reference identity, targets or feature panel")
    for pair, donor in ((run.matched, case.intended), (run.swapped, case.alternate)):
        if pair is not None and (
            pair.case != case.key or pair.receiver != donor or pair.source != ref.source
            or pair.features != ref.features or pair.targets != ref.targets
        ):
            raise ValueError("Mismatched comparison, receiver, panel or target order")

    # The same scale and same two D matrices apply to all eight losses.
    if len(run.B) != 32 or any(len(row) != 64 for row in run.B):
        raise ValueError("Expected 32 × 64 intended B")
    sigma = bandwidth(run.B)
    dx, dy = ref.matrices
    if any(len(d) != 8 or any(len(row) != 64 for row in d) for d in (dx, dy)):
        raise ValueError("Expected 8 × 64 target references")
    if run.matched is None or run.swapped is None:
        return None
    try:
        mx, my = (validate(p, 64) for p in run.matched.matrices)
        sx, sy = (validate(p, 64) for p in run.swapped.matrices)
    except ValueError:
        return None  # Preserve the assignment, withhold both contrasts.

    def change(matched, swapped, reference):
        return mmd2(swapped, reference, sigma) - mmd2(matched, reference, sigma)

    # X and Y always refer to the fixed reference, even under target exchange.
    return (change(mx, sx, dx), change(my, sy, dy),
            change(my, sy, dx), change(mx, sx, dy))


def _reversal(values):
    return min(values) < -1e-12 and max(values) > 1e-12


def _effects(values):
    x, y, rx, ry = values
    correct = (x + y) / 2
    reversed_delta = (rx + ry) / 2
    return dict(delta_x=x, delta_y=y, delta=correct, reversed_delta_x=rx, reversed_delta_y=ry,
                reversed_delta=reversed_delta, shared=(correct + reversed_delta) / 2,
                target_sensitive=(correct - reversed_delta) / 2,
                target_sign_reversal=_reversal([correct, reversed_delta]))


def _mean(rows):
    return tuple(fmean(col) for col in zip(*rows, strict=True))


def _receiver_mean(complete, i):
    return _mean(_mean(row[i] for row in rows) for rows in complete.values())


def summarize(cases):
    """Average complete cases within intended receiver, then equally across receivers and roles.

    Positive delta favors matched forecasts. A reversal under target exchange
    can reflect target discrimination. Neither component isolates a donor effect.
    """
    seen, donors, available = set(), set(), Counter()
    complete = defaultdict(list)
    panel_reversals = 0
    for case in cases:
        if not case.key or case.key in seen:
            raise ValueError("Missing or duplicate comparison key")
        seen.add(case.key)
        sources = (case.intended, case.alternate, case.third)
        if not _distinct(sources, 3):
            raise ValueError("Expected three distinct panel donors")
        donors.add(case.intended)
        by_source = {}
        targets = None
        for run in case.runs:
            source = run.references.source
            if source not in sources or source in by_source:
                raise ValueError("Unplanned or repeated panel source")
            if targets is not None and targets != run.references.targets:
                raise ValueError("Changed target order across panels")
            targets = run.references.targets
            by_source[source] = _loss_changes(case, run)
        results = tuple(by_source.get(source) for source in sources)
        available.update(role for role, r in zip(ROLES, results) if r is not None)
        if None not in results:
            complete[case.intended].append(results)
            panel_reversals += _reversal([_effects(r)["delta"] for r in results])

    if not seen:
        raise ValueError("Expected a nonempty planned roster")
    n = sum(map(len, complete.values()))
    means = [_receiver_mean(complete, i) for i in range(len(ROLES))] if n else []
    effects = {role: _effects(means[i]) if n else None for i, role in enumerate(ROLES)}
    return dict(
        assigned_cases=len(seen), complete_cases=n, incomplete_cases=len(seen) - n,
        assigned_receivers=len(donors), complete_receivers=len(complete),
        available_cases={role: available[role] for role in ROLES},
        by_panel_source=effects, balanced=_effects(_mean(means)) if n else None,
        panel_sign_reversal=_reversal([r["delta"] for r in effects.values()]) if n else None,
        cases_with_panel_sign_reversal=panel_reversals, donor_specific_claim="withheld",
    )


def synthetic_demo():
    """Each panel favors its selecting donor. The independent third panel is neutral."""
    donors = ("a", "b", "c")
    targets = ([[1] * 64] * 8, [[4] * 64] * 8)
    cases = []
    for i, intended in enumerate(donors):
        alternate, third = donors[(i + 1) % 3], donors[(i + 2) % 3]
        key = f"toy-{i}"
        runs = []
        for source in donors:
            features = tuple(f"{source}-{j}" for j in range(64))

            def pair(receiver, matrices):
                return LockedPair(key, source, receiver, features, ("X", "Y"), matrices)

            def forecast(receiver):
                return pair(receiver, targets if source == receiver else targets[::-1])

            runs.append(PanelRun([[j % 3] * 64 for j in range(32)], pair(intended, targets),
                                 forecast(intended), forecast(alternate)))
        cases.append(Comparison(key, intended, alternate, third, tuple(runs)))
    return summarize(cases)
