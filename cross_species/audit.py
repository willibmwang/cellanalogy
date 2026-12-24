"""Check minimum three unique donors per domain using aggregate metadata. Python 3.10+."""
import csv
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABEL = json.loads((ROOT / 'ontology.json').read_text())
SCENARIOS = {
    'Mouse lemur': ('Tabula', ['Mouse lemur']),
    'Mouse': ('Tabula', ['Mouse']),
    'Matched Tabula': ('Tabula', ['Mouse lemur', 'Mouse']),
    'Five primates': ('MTG', ['Chimpanzee', 'Gorilla', 'Rhesus macaque', 'Marmoset']),
    'Matched cortex': ('GSE229169', ['Macaque', 'Marmoset']),
}
MIN_DONORS = 3
FLOORS = (8, 16, 32, 64, 128, 256)


def load():
    groups = defaultdict(lambda: defaultdict(Counter))
    with (ROOT / 'group_counts.csv').open() as f:
        for r in csv.DictReader(f):
            key = r['dataset'], r['species'], r['tissue']
            groups[key][r['unit']][r['cell_type']] += int(r['n'])
    return groups


def donors_with(donors, minimum):
    labels = set().union(*donors.values())
    return {k: {d for d, counts in donors.items() if counts[k] >= minimum} for k in labels}


def screen(groups, dataset, sources, floor):
    """Select one shared 11/11/10 allocation per complete block, before evaluating models."""
    for (study, species, tissue), human in sorted(groups.items()):
        if study != dataset or species != 'Human':
            continue
        domains = [human] + [groups.get((study, animal, tissue), {}) for animal in sources]
        if min(map(len, domains)) < MIN_DONORS:
            continue
        panels = [{k: donors_with(d, k) for k in {10, 11, floor if i == 0 else 16}}
                  for i, d in enumerate(domains)]
        celltypes = set.intersection(*(set(panel[10]) for panel in panels))
        anchors = sorted(x for x in celltypes if all(len(p[10][x]) >= MIN_DONORS for p in panels))
        for y in sorted(celltypes):
            ys = [p[floor if i == 0 else 16][y] for i, p in enumerate(panels)]
            if min(map(len, ys)) < MIN_DONORS:
                continue
            for triple in combinations([x for x in anchors if x != y], 3):
                best = None
                for small in triple:
                    sets = [targets.intersection(*(panel[10 if x == small else 11][x] for x in triple))
                            for targets, panel in zip(ys, panels)]
                    support = tuple(map(len, sets))
                    if min(support) < MIN_DONORS:
                        continue
                    # Maximize eligible human donors, then the smallest source group.
                    # Keep the lexicographically first ten-cell type on ties.
                    rank = (support[0], min(support[1:]), sum(support))
                    if best is None or rank > best[0]:
                        best = (rank, small, sets)
                if best:
                    _, small, sets = best
                    ordered = tuple(x for x in triple if x != small) + (small,)
                    yield tissue, y, ordered, sets


def three_human_summary(groups, study, sources):
    # With exactly 3 humans, all must support the same template at every floor.
    # One pass suffices. Cache the minimum density per eligible target label.
    totals = Counter()
    for t, y, _, sets in screen(groups, study, sources, 8):
        assert len(groups[study, 'Human', t]) == MIN_DONORS
        totals[t, y] += 1
    for floor in FLOORS:
        selected = {(t, y): n for (t, y), n in totals.items()
                    if min(d[y] for d in groups[study, 'Human', t].values()) >= floor}
        for tissue in [None] + sorted({t for t, y in selected}):
            sub = [n for (t, y), n in selected.items() if tissue is None or tissue == t]
            yield dict(min_real_D=floor, tissue=tissue or 'All', templates=sum(sub),
                       designs=sum(sub) * MIN_DONORS, target_groups=len(sub) * MIN_DONORS,
                       human_donors=MIN_DONORS if sub else 0)


def summarize(groups):
    for name, (study, sources) in SCENARIOS.items():
        if study == 'MTG':
            for r in three_human_summary(groups, study, sources):
                yield dict(scenario=name, **r)
            continue
        for floor in FLOORS:
            rows = list(screen(groups, study, sources, floor))
            for tissue in [None] + sorted({r[0] for r in rows}):
                selected = [r for r in rows if tissue is None or r[0] == tissue]
                targets = {(t, y, d) for t, y, _, sets in selected for d in sets[0]}
                yield dict(scenario=name, min_real_D=floor,
                           tissue=LABEL.get(tissue, tissue) if tissue else 'All',
                           templates=len(selected), designs=sum(len(r[3][0]) for r in selected),
                           target_groups=len(targets), human_donors=len({k[2] for k in targets}))


if __name__ == '__main__':
    groups = load()
    result = list(summarize(groups))
    with (ROOT / 'capacity.csv').open('w') as f:
        out = csv.DictWriter(f, fieldnames=list(result[0]), lineterminator='\n')
        out.writeheader()
        out.writerows(result)
    for r in result:
        if r['tissue'] == 'All' and r['min_real_D'] in (8, 64):
            print(r)
