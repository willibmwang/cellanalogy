"""Synthetic paired controls. Only the Poisson worker needs NumPy."""

from copy import deepcopy
from importlib.util import find_spec
import unittest

from evaluation.shortcut_controls import poisson_swap, stratified_b
from evaluation.worker import predict


def support():
    return dict(
        A=[[0]] * 11 + [[35]] * 11 + [[80]] * 10,
        B=[[i] * 64 for i in range(32)],
        anchor_block_sizes=[11, 11, 10],
        output_shape=[8, 64],
    )


class StratifiedTests(unittest.TestCase):
    def test_draws_preserve_allocation_without_replacement(self):
        packet = support()
        for seed in range(100):
            for rows in stratified_b(packet, seed):
                self.assertEqual(len(rows), 8)
                self.assertEqual(len(set(map(tuple, rows))), 8)
                for group, block in ((rows[:3], packet["B"][:11]),
                                     (rows[3:6], packet["B"][11:22]),
                                     (rows[6:], packet["B"][22:])):
                    self.assertTrue(all(row in block for row in group))

    def test_streams_depend_only_on_seed_and_b(self):
        packet = support()
        left, right = stratified_b(packet, 11)
        self.assertNotEqual(left, right)
        self.assertNotEqual([left, right], stratified_b(packet, 12))
        changed = dict(packet, A=None, C=[[999]], D=[[1000]], pair=123)
        self.assertEqual([left, right], stratified_b(changed, 11))
        first, second = stratified_b(packet, 11, shared=True)
        self.assertEqual((first, second), (left, left))
        first[0][0] = -1
        self.assertEqual(second, left)
        self.assertEqual(packet, support())

    def test_reject_wrong_partition_or_width(self):
        packet = support()
        with self.assertRaises(ValueError):
            stratified_b(dict(packet, anchor_block_sizes=[10, 11, 11]), 11)
        packet["B"][-1].pop()
        with self.assertRaises(ValueError):
            stratified_b(packet, 11)


@unittest.skipUnless(find_spec("numpy"), "Install NumPy for Poisson controls")
class PoissonSwapTests(unittest.TestCase):
    def setUp(self):
        self.packet = support()
        self.queries = [dict(C=[[0]] * 16), dict(C=[[35]] * 16)]

    def test_exact_exchange_reproduces_worker_and_preserves_inputs(self):
        before = deepcopy((self.packet, self.queries))
        expected = [predict({**self.packet, **q}, "poisson-abc", 11) for q in self.queries]
        original, shuffled, exchanged = poisson_swap(self.packet, self.queries, 11)
        self.assertEqual(original, expected)
        self.assertEqual(shuffled, expected[::-1])
        self.assertTrue(exchanged)
        self.assertEqual((self.packet, self.queries), before)

    def test_third_anchor_stays_fixed(self):
        self.queries[1] = dict(C=[[80]] * 16)
        original, shuffled, exchanged = poisson_swap(self.packet, self.queries, 11)
        self.assertNotEqual(original[0], shuffled[0])
        self.assertEqual(original[1], shuffled[1])
        self.assertFalse(exchanged)

    def test_equal_forecasts_never_count_as_exchange(self):
        self.packet["B"] = [[20] * 64] * 32
        original, shuffled, exchanged = poisson_swap(self.packet, self.queries, 11)
        self.assertEqual(original[0], original[1])
        self.assertEqual(shuffled, original[::-1])
        self.assertFalse(exchanged)
