"""Build synthetic format controls and the separately approved streaming requests offline."""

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


STREAM_POLICY = "counts_object_stream_v1"


def schema_format():
    count = {"type": "integer", "minimum": 0, "maximum": 2**31 - 1}
    schema = array(8, array(64, count))
    return {
        "type": "json_schema",
        "json_schema": {"name": "count_matrix", "strict": True, "schema": schema},
    }


def streaming_body(body):
    """Preserve prompts and provider reasoning defaults. No output token cap."""
    if set(body) != {"model", "messages", "stream"} or body["stream"] is not False:
        raise ValueError("Expected the original uncapped request")
    system, user = body["messages"]
    old = "Return only a JSON array of eight rows"
    new = 'Return only a JSON object with exactly one key "counts" containing an array of eight rows'
    if system["content"].count(old) != 1:
        raise ValueError("Unknown matrix instruction")
    instruction = dict(system, content=system["content"].replace(old, new))
    matrix = schema_format()["json_schema"]["schema"]
    schema = dict(type="object", required=["counts"], additionalProperties=False,
                  properties={"counts": matrix})
    fmt = dict(type="json_schema", json_schema=dict(name="cell_counts", strict=True, schema=schema))
    return dict(body, messages=[instruction, user], response_format=fmt, stream=True,
                stream_options={"include_usage": True})


def request_body(repo, packet, policy, max_tokens=None):
    body = make_body(repo, packet, max_tokens=max_tokens)
    if policy == STREAM_POLICY:
        return streaming_body(body)
    if policy != "provider_default":
        raise ValueError("Unknown Modal output policy")
    return body


def cases(alias):
    """Vary only the instruction or the provider's output constraint in each control."""
    for track in TRACKS:
        for condition in CONDITIONS:
            body = make_body(alias, packet(track))
            if condition == "explicit":
                body["messages"][0]["content"] += EXPLICIT
            elif condition == "schema":
                body["response_format"] = schema_format()
            yield track, condition, body
