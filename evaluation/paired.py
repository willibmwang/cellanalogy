"""Organizer-side reconstruction of the 59-pair alpha-003 preview.

The first pin binds the original offline organizer ledger, including row assignments.
The second binds the 118 worker messages sorted by their own hashes. Never forward
the ledger, pairs, or request digests to a provider.
"""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from alpha.coverage import donor_key
from alpha.verify import require
from tools.reconstruct_pairs import AlignedHumanEpisode, packets, selected
from .calibration import pools
from .pilot_catalog import request_packet
from .protocol import Case, Episode, digest, encode
from .runner import snapshot

ARM_COUNTS = {"animal-human": 24, "human-human": 23, "cross-assay": 12}
N = 2 * sum(ARM_COUNTS.values())
ROSTER = "da68837273ca54a898600a7ddb675fa189a83d5e9a07f76969e8e9bb87a03e6a"
MESSAGES = "e41fc2cea8cbd24cbe9effa5c9e1d646fdc036061a79f1646c979ea0c3f91365"


@dataclass(frozen=True)
class Pair:
    number: int
    arm: str
    direction: str
    left: Episode
    right: Episode
    keys: tuple[str, str]


def _packet(episode):
    return request_packet(episode, allow_donor=isinstance(episode, AlignedHumanEpisode))


def build(reader):
    """Rebuild from measured development data. Do not open any D expression panel."""
    card = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
    require(
        snapshot(reader)["manifest_sha256"] == digest(json.loads(card.read_bytes())),
        "Expected alpha-003 development",
    )
    tasks = list(reader.tasks())
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    spare = pools(reader, tasks)
    plan = list(selected(reader, tasks, donors, spare))
    require(Counter(arm for arm, _, _ in plan) == ARM_COUNTS, "Wrong preview allocation")
    # Reuse the initial audit of panel, role, support, joint donor and spare-cell constraints.
    _, ledger, _ = packets(reader, plan, tasks, donors, spare)
    raw = b"".join(encode(row) + b"\n" for row in ledger)
    require(sha256(raw).hexdigest() == ROSTER, "Paired assignments changed")
    visible = {i for row in ledger for role in "ABC" for i in row["task"][role]}
    hidden = {i for row in ledger for i in row["task"]["D"]}
    require(visible.isdisjoint(hidden), "Reference exposed as an input")

    pairs = []
    for number, (arm, direction, both) in enumerate(plan, 1):
        cls = AlignedHumanEpisode if arm == "human-human" else Episode
        left, right = [cls(reader, Case(t, t)) for t in both]
        if arm == "human-human":
            for t in both:
                giver = {donors[i] for k in "AC" for i in t[k]}
                receiver = {donors[i] for k in "BD" for i in t[k]}
                require(
                    t["track"] == "donor"
                    and t["giver"] == t["receiver"]
                    and len(giver) == len(receiver) == 1
                    and giver.isdisjoint(receiver),
                    "Expected two distinct donors within one human study",
                )
        keys = (digest(_packet(left)), digest(_packet(right)))
        pairs.append(Pair(number, arm, direction, left, right, keys))
    return pairs


def serialize(pairs):
    """Produce only the frozen system and user messages, without neighboring pair order."""
    by_key = {}
    for pair in pairs:
        for key, ep in zip(pair.keys, (pair.left, pair.right), strict=True):
            packet = _packet(ep)
            require(key == digest(packet) and key not in by_key, "Changed or duplicate prompt")
            by_key[key] = encode(packet)
    raw = b"".join(by_key[k] + b"\n" for k in sorted(by_key))
    require(len(by_key) == N and sha256(raw).hexdigest() == MESSAGES, "Wrong paired messages")
    return raw
