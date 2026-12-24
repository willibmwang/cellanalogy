"""Count matched multimodal templates with at least 3 distinct donors."""
import csv
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).parent


def candidates(path):
    by_batch = defaultdict(Counter)
    with path.open() as handle:
        for r in csv.DictReader(handle):
            by_batch[r['donor'], r['batch']][r['cell_type']] += int(r['n'])
    # All four types in a single batch. Only then collapse sites to the donor.
    batch_keys = list(by_batch)
    types = sorted(set().union(*by_batch.values()))
    def support(ct, n):
        return {i for i, key in enumerate(batch_keys) if by_batch[key][ct] >= n}
    enough = {n: {ct: support(ct, n) for ct in types} for n in (10, 11, 24)}
    for target in types:
        target_batches = enough[24][target]
        if len(target_batches) < 3:
            continue
        options = [ct for ct in types if ct != target and len(target_batches & enough[10][ct]) >= 3]
        for a, b, c in combinations(options, 3):
            common = target_batches & enough[10][a] & enough[10][b] & enough[10][c]
            if len(common) < 3:
                continue
            eligible = set()
            for big1, big2 in combinations((a, b, c), 2):
                batches = common & enough[11][big1] & enough[11][big2]
                donors = {batch_keys[i][0] for i in batches}
                if len(donors) >= 3:
                    eligible.update(donors)
            if eligible:
                yield target, (a, b, c), eligible


if __name__ == '__main__':
    for name in ('cite', 'multiome'):
        groups = set()
        n = 0
        for target, anchors, donors in candidates(ROOT / f'bmmc_{name}.csv'):
            n += 1
            groups.update((d, target) for d in donors)
        print(name, n, 'templates,', len(groups), 'donor-target pairs,',
              len({y for d, y in groups}), 'target types,', len({d for d, y in groups}), 'donors')
