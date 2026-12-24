"""Direction-balanced primate panels with a fixed minimum in EVERY donor."""
import csv
from itertools import permutations
from math import comb
from pathlib import Path
if __package__:
    from .audit import FLOORS, MIN_DONORS, load
else:
    from audit import FLOORS, MIN_DONORS, load

ROOT = Path(__file__).resolve().parent


def conserved(groups, species, floor=16):
    # Each eligible type can serve as either a giver target or an anchor.
    if any(len(groups[sp]) < MIN_DONORS for sp in species):
        return set()
    return set.intersection(*({k for k, n in donor.items() if n >= floor}
                              for sp in species for donor in groups[sp].values()))


def directions(data):
    for study in ('MTG', 'GSE229169'):
        groups = {species: counts for (d, species, _), counts in data.items() if d == study}
        for panel in ('All species', 'Pair only'):
            for giver, receiver in permutations(sorted(groups), 2):
                species = sorted(groups) if panel == 'All species' else [giver, receiver]
                types = conserved(groups, species)
                for floor in FLOORS:
                    targets = types & conserved(groups, [receiver], floor)
                    triples = comb(len(types)-1, 3) if len(types) >= 4 else 0
                    yield dict(study=study, panel=panel, giver=giver, receiver=receiver,
                               min_real_D=floor, giver_donors=len(groups[giver]),
                               receiver_donors=len(groups[receiver]), anchor_pool=len(types),
                               eligible_targets=len(targets), templates=len(targets)*triples,
                               receiver_target_groups=len(groups[receiver])*len(targets))


if __name__ == '__main__':
    data = load()
    rows = list(directions(data))
    with (ROOT / 'directions.csv').open('w') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    mtg = {sp: v for (study, sp, _), v in data.items() if study == 'MTG'}
    core = conserved(mtg, sorted(mtg))
    with (ROOT / 'five_primate_core.csv').open('w') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['consensus_type'] + [sp + ' minimum per donor' for sp in sorted(mtg)])
        for label in sorted(core):
            writer.writerow([label] + [min(d[label] for d in mtg[sp].values()) for sp in sorted(mtg)])
