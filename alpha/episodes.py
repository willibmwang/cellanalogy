"""Construct matched population generation tasks from prequalified measured cells."""

from collections import defaultdict, deque
from hashlib import sha256
from itertools import combinations
from random import Random

QUOTAS = (11, 11, 10)
MIN_DONORS = 3
SEED = 20261224


def rng(*parts):
    return Random(sha256(repr((SEED, parts)).encode()).digest())


def split(obs):
    """Reserve the same eight cells in a group for every direction and task."""
    pools = {}
    fields = ["source", "donor", "unit", "cell_type"]
    for key, positions in obs.groupby(fields, observed=True, sort=True).indices.items():
        rows = sorted(positions.tolist(), key=lambda i: obs.index[i])
        rng(*key).shuffle(rows)
        pools[key] = (rows[8:], rows[:8]) if len(rows) >= 24 else (rows, [])
    return pools


def support(pools, source):
    panel = defaultdict(set)
    for (name, donor, unit, label), (context, hidden) in pools.items():
        if name == source:
            for minimum in (10, 11, 16):
                if len(context) >= minimum and (minimum != 16 or hidden):
                    panel[label, minimum].add((donor, unit))
    return panel


def unique_donors(units):
    return len({d for d, _ in units})


def templates(panels, limit):
    """Cycle targets so an abundant type cannot consume the template budget."""

    def compatible(target, anchors):
        options = [
            x
            for x in anchors
            if x != target and all(unique_donors(p[target, 16] & p[x, 10]) >= MIN_DONORS for p in panels)
        ]
        rng("anchors", target).shuffle(options)
        for triple in combinations(options, 3):
            for small in sorted(triple):
                order = sorted(x for x in triple if x != small) + [small]
                units = [
                    p[target, 16].intersection(*(p[x, n] for x, n in zip(order, QUOTAS))) for p in panels
                ]
                if all(unique_donors(u) >= MIN_DONORS for u in units):
                    yield target, order, units
                    break

    def common(n):
        return sorted(
            set.intersection(
                *[
                    {x for (x, k), u in p.items() if k == n and unique_donors(u) >= MIN_DONORS}
                    for p in panels
                ]
            )
        )

    anchors = common(10)
    queue = deque(compatible(target, anchors) for target in common(16))
    while queue and limit:
        it = queue.popleft()
        item = next(it, None)
        if item:
            yield item
            limit -= 1
            queue.append(it)


def select_units(source, target, anchors, units):
    # A repeat site cannot count as another donor.
    options = defaultdict(list)
    for donor, unit in sorted(units):
        options[donor].append(unit)
    rand = rng(source, target, *anchors)
    selected = [(source, d, rand.choice(sites)) for d, sites in options.items()]
    rand.shuffle(selected)
    return selected


def make_tasks(pools, names, paired, limit):
    """Yield both directions. Each template exercises every supporting donor."""
    panels = [support(pools, name) for name in names]
    for target, anchors, candidates in templates(panels, limit):
        selected = [select_units(name, target, anchors, units) for name, units in zip(names, candidates)]
        for i in range(max(map(len, selected))):
            units = [choices[i % len(choices)] for choices in selected]
            for reverse in (False, True):
                giver, receiver = (units[-1], units[0]) if reverse else (units[0], units[-1])
                mods = ["rna", paired or "rna"]
                if reverse:
                    mods.reverse()

                def sample(unit):
                    return [row for x, n in zip(anchors, QUOTAS) for row in pools[unit + (x,)][0][:n]]

                yield dict(
                    track="modality" if paired else "species",
                    giver=giver[0],
                    receiver=receiver[0],
                    modalities=mods,
                    target=target,
                    anchors=anchors,
                    A=sample(giver),
                    B=sample(receiver),
                    C=pools[giver + (target,)][0][:16],
                    D=pools[receiver + (target,)][1],
                )
