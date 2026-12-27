"""Match validated development cortex pairs by exact human receiver evidence."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass


GIVERS = ("mtg_marmoset", "mtg_rhesus")


@dataclass(frozen=True)
class CortexPair:
    """One pair with resolved donor identities and ordered target requests."""

    giver: str
    giver_donor: str
    receiver_donor: str
    anchors: tuple[str, str, str]
    targets: tuple[str, str]
    b_rows: tuple[int, ...]
    d_rows: tuple[tuple[int, ...], tuple[int, ...]]
    receiver_features: tuple[str, ...]
    requests: tuple[str, str]

    def receiver_key(self):
        # D cells are unordered within each target, but target order matters.
        return (
            self.receiver_donor,
            self.anchors,
            self.targets,
            self.b_rows,
            tuple(tuple(sorted(rows)) for rows in self.d_rows),
            self.receiver_features,
        )


def match_cortex_pairs(
    pairs: Iterable[CortexPair], *, minimum_donors: int = 3
) -> list[tuple[CortexPair, CortexPair]]:
    """Return marmoset/rhesus matches for adequately supported templates."""
    if minimum_donors < 1:
        raise ValueError("minimum_donors must be positive")

    by_giver: dict[str, dict[tuple, CortexPair]] = {giver: {} for giver in GIVERS}
    for pair in pairs:
        giver_pairs = by_giver[pair.giver]
        key = pair.receiver_key()
        if key in giver_pairs:
            raise ValueError(f"Ambiguous receiver match for {pair.giver}")
        giver_pairs[key] = pair

    marmoset, rhesus = (by_giver[giver] for giver in GIVERS)
    templates = defaultdict(list)
    for key in sorted(marmoset.keys() & rhesus.keys()):
        pair = marmoset[key]
        templates[pair.anchors, pair.targets].append((pair, rhesus[key]))

    matches = []
    for template in sorted(templates):
        candidates = templates[template]
        receivers = {left.receiver_donor for left, _ in candidates}
        marmoset_donors = {left.giver_donor for left, _ in candidates}
        rhesus_donors = {right.giver_donor for _, right in candidates}
        if min(len(receivers), len(marmoset_donors), len(rhesus_donors)) >= minimum_donors:
            matches.extend(candidates)
    return matches
