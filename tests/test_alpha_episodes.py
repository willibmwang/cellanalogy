import unittest
from alpha.episodes import make_tasks


def example(n_donors=3, batches=1):
    pools = {}
    offset = 0
    for name in ["s1", "s2"]:
        for donor in range(n_donors):
            for unit in range(batches):
                for label, size in zip("abcd", [11, 10, 11, 24]):
                    rows = list(range(offset, offset + size))
                    offset += size
                    pools[name, donor, unit, label] = (rows[8:], rows[:8]) if size == 24 else (rows, [])
    return pools


class EpisodeTests(unittest.TestCase):
    def test_pairs(self):
        pools = example()
        tasks = list(make_tasks(pools, ["s1", "s2"], None, 10))
        self.assertEqual(len(tasks), 6)
        self.assertEqual(tasks[0]["B"], tasks[1]["A"])
        self.assertEqual(tasks[0]["anchors"], ["a", "c", "b"])
        self.assertEqual([len(tasks[0][x]) for x in "ABCD"], [32, 32, 16, 8])
        visible = {r for t in tasks for k in "ABC" for r in t[k]}
        self.assertFalse(visible.intersection(r for t in tasks for r in t["D"]))

    def test_paired_cells(self):
        tasks = list(make_tasks(example(3, 2), ["s1"], "protein", 10))
        self.assertEqual(len(tasks), 6)
        self.assertTrue(all(t["A"] == t["B"] for t in tasks))

    def test_repeated_sites_cannot_rescue_missing_donor(self):
        self.assertFalse(list(make_tasks(example(2, 3), ["s1"], "protein", 10)))

    def test_all_four_types_must_cooccur(self):
        pools = example(4)
        del pools["s1", 0, 0, "a"], pools["s1", 1, 0, "b"]
        self.assertFalse(list(make_tasks(pools, ["s1", "s2"], None, 10)))
