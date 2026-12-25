"""Unscored format controls for the CellAnalogy Modal worker. No network or measured cells."""

import json
import random

from ..runner import frozen_prefix
from .modal_api import make_body

TRACKS = ("species", "donor", "modality")
CONDITIONS = ("original", "explicit", "schema")
EXPLICIT = (
    " Output exactly 8 arrays of exactly 64 integers each, nested inside one JSON array."
    " Begin with [[ and end with ]]. No Markdown, code fences, labels or commentary."
)


def array(length, items):
    return {"type": "array", "minItems": length, "maxItems": length, "items": items}


def packet(track):
    """Use the pilot's prompt, dimensions and field layout with artificial features and counts."""
    rng = random.Random(101 + TRACKS.index(track))

    def cells(n):
        return [rng.choices([0, 1, 2, 3, 4, 8, 16], weights=[73, 13, 6, 3, 2, 2, 1], k=64)
                for _ in range(n)]

    def panel(species, modality):
        return dict(species=species, modality=modality, assay="synthetic",
                    feature_names=[f"Feature{i:03d}" for i in range(64)],
                    feature_ids=[f"SYNTH{i:010d}" for i in range(64)])

    giver = panel("Mouse" if track == "species" else "Human", "rna")
    receiver = panel("Human", "protein" if track == "modality" else "rna")
    support = dict(track=track, tissue="synthetic", anchor_block_sizes=[11, 11, 10],
                   giver=giver, receiver=receiver, paired_anchors=(track == "modality"),
                   output_shape=[8, 64], A=cells(32), B=cells(32))
    state = frozen_prefix(support)
    data = dict(support=json.loads(json.dumps(state["support"], sort_keys=True)), query=dict(C=cells(16)))
    return {"messages": [
        {"role": "system", "content": state["system"]},
        {"role": "user", "content": json.dumps(data, separators=(",", ":"))},
    ]}


def cases(alias):
    """Vary only the instruction or the provider's output constraint in each control."""
    for track in TRACKS:
        for condition in CONDITIONS:
            body = make_body(alias, packet(track))
            if condition == "explicit":
                body["messages"][0]["content"] += EXPLICIT
            elif condition == "schema":
                count = {"type": "integer", "minimum": 0, "maximum": 2**31 - 1}
                schema = array(8, array(64, count))
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "count_matrix", "strict": True, "schema": schema},
                }
            yield track, condition, body
