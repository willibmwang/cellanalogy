from collections import Counter
from itertools import islice
from cross_species.directions import directions, conserved
import unittest

from cross_species.audit import LABEL, MIN_DONORS, SCENARIOS, load, screen


class DonorSupport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()

    def test_cooccurrence(self):
        # Each type exists in 3 donors, but none of the 4 donors has all types.
        complete = Counter(a=11, b=11, c=10, y=16)
        h = {d: complete.copy() for d in range(3)}
        s = {d: complete.copy() for d in range(4)}
        groups = {('x', 'Human', 't'): h, ('x', 'Source', 't'): s}
        self.assertEqual(len(list(screen(groups, 'x', ['Source'], 8))), 1)
        for donor, key in enumerate(complete):
            del s[donor][key]
        self.assertFalse(list(screen(groups, 'x', ['Source'], 8)))

    def test_shared_allocation(self):
        # Different domains can only supply ten of different anchors.
        g = {('x', animal, 't'): {i: Counter(a=a, b=b, c=11, y=16) for i in range(3)}
             for animal, a, b in [('Human', 11, 11), ('S1', 10, 11), ('S2', 11, 10)]}
        self.assertTrue(list(screen(g, 'x', ['S1'], 8)))
        self.assertTrue(list(screen(g, 'x', ['S2'], 8)))
        self.assertFalse(list(screen(g, 'x', ['S1', 'S2'], 8)))

    def test_lung_contrast(self):
        keys = {name: key for key, name in LABEL.items()}
        def count(species, anchors, target):
            donors = self.data['Tabula', species, keys['lung']]
            slots = zip(anchors + [target], [11, 11, 10, 64 if species == 'Human' else 16])
            requirements = list(slots)
            return sum(all(c[keys[name]] >= n for name, n in requirements) for c in donors.values())
        self.assertEqual(count('Mouse lemur', ['B cell', 'natural killer cell', 'monocyte'],
                               'CD4-positive, alpha-beta T cell'), 2)
        anchors = ['natural killer cell', 'vein endothelial cell', 'pulmonary alveolar type 2 cell']
        self.assertEqual([count(s, anchors, 'CD8-positive, alpha-beta T cell')
                          for s in ['Mouse', 'Mouse lemur', 'Human']], [3, 4, 3])

    def test_primates(self):
        mtg = {sp: v for (study, sp, _), v in self.data.items() if study == 'MTG'}
        self.assertEqual(sum(map(len, mtg.values())), 20)
        self.assertEqual(len(conserved(mtg, sorted(mtg))), 33)
        shared = [r for r in directions(self.data) if r['study'] == 'MTG'
                  and r['min_real_D'] == 8 and r['panel'] == 'All species']
        self.assertEqual(len(shared), 20)
        self.assertTrue(all(r['templates'] == 163680 for r in shared))
        self.assertTrue(all(r['giver'] != r['receiver'] for r in shared))

    def test_template_support(self):
        for name, (dataset, sources) in SCENARIOS.items():
            result = list(islice(screen(self.data, dataset, sources, 8), 6000))
            self.assertTrue(result, name)
            for tissue, target, anchors, groups in result:
                self.assertEqual(len(groups), len(sources) + 1)
                self.assertEqual(len({target, *anchors}), 4)
                for i, (sp, ids) in enumerate(zip(['Human'] + sources, groups)):
                    self.assertGreaterEqual(len(set(ids)), MIN_DONORS)
                    for donor in ids:
                        counts = self.data[dataset, sp, tissue][donor]
                        for anchor, n in zip(anchors, [11, 11, 10]):
                            self.assertGreaterEqual(counts[anchor], n)
                        self.assertGreaterEqual(counts[target], 16 if i else 8)
