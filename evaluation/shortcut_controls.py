"""Paired sensitivity controls using only visible support and query packets."""

import random

from .protocol import digest
from .worker import predict


def _receiver(support):
    b = support["B"]
    if tuple(support["anchor_block_sizes"]) != (11, 11, 10) or len(b) != 32:
        raise ValueError("Expected 11/11/10 receiver anchor blocks")
    if tuple(support["output_shape"]) != (8, 64) or any(len(row) != 64 for row in b):
        raise ValueError("Expected 64 receiver features and eight output rows")
    return b


def stratified_b(support, seed, *, shared=False):
    """Sample 3/3/2 B rows per forecast. The shared control reuses stream zero."""
    b = _receiver(support)
    blocks = (b[:11], b[11:22], b[22:])
    key = digest(["stratified-b", seed, b])

    def draw(stream):
        rng = random.Random(digest([key, stream]))
        return [
            list(row)
            for block, count in zip(blocks, (3, 3, 2), strict=True)
            for row in rng.sample(block, count)
        ]

    return [draw(0), draw(0 if shared else 1)]


def poisson_swap(support, queries, seed):
    """Swap only the first two A blocks, holding B, queries and Poisson seed fixed."""
    b = _receiver(support)
    a = support["A"]
    if len(a) != len(b) or len(queries) != 2:
        raise ValueError("Expected 32 giver anchors and two queries")

    def forecasts(anchors):
        packet = dict(A=anchors, B=b, anchor_block_sizes=support["anchor_block_sizes"],
                      output_shape=support["output_shape"])
        return [predict(dict(packet, C=q["C"]), "poisson-abc", seed) for q in queries]

    original = forecasts(a)
    shuffled = forecasts(a[11:22] + a[:11] + a[22:])
    is_exchange = original[0] != original[1] and shuffled == original[::-1]
    return original, shuffled, is_exchange
