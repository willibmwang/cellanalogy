"""Fit on one support packet or generate from a frozen state and a separate query."""

import argparse
import hashlib
import json
import random
import sys


METHODS = ("resample-b", "mean-b", "zero", "poisson-b", "poisson-abc")


def fit(support, method, seed=0):
    """Freeze a JSON-serializable comparator before seeing C. Only Poisson methods need NumPy."""
    if "C" in support or "D" in support:
        raise ValueError("Support must exclude C and D")
    count, width = support["output_shape"]
    if count != 8 or width < 1:
        raise ValueError("Expected eight rows and at least one receiver feature")
    state = dict(method=method, output_shape=[count, width])
    if method == "zero":
        return dict(state, fixed=[[0] * width for _ in range(count)])

    anchors = support["B"]
    if not anchors or any(len(row) != width for row in anchors):
        raise ValueError("B must have the requested receiver width")
    if method == "mean-b":
        means = [round(sum(column) / len(anchors)) for column in zip(*anchors)]
        return dict(state, fixed=[means.copy() for _ in range(count)])
    # Paired controls with the same B share a seed regardless of method or task ID.
    key = hashlib.sha256(json.dumps([seed, anchors], separators=(",", ":"), allow_nan=False).encode())
    if method == "resample-b":
        rng = random.Random(key.digest())
        return dict(state, fixed=[row.copy() for row in rng.sample(anchors, count)])
    if method not in ("poisson-b", "poisson-abc"):
        raise ValueError(f"Unknown comparator {method!r}")

    import numpy as np

    state["key"] = key.hexdigest()
    b = np.asarray(anchors, dtype=float)
    if method == "poisson-b":
        return dict(state, rates=[b.mean(axis=0).tolist()])

    if not support.get("A"):
        raise ValueError("poisson-abc requires A at fit time")
    sizes = support["anchor_block_sizes"]
    if min(sizes) < 1 or sum(sizes) != len(b) or len(support["A"]) != len(b):
        raise ValueError("Anchor blocks must partition both A and B")
    cuts = np.cumsum(sizes)[:-1]
    blocks = np.split(np.asarray(support["A"], dtype=float), cuts)
    state["centers"] = np.log1p([block.mean(axis=0) for block in blocks]).tolist()
    state["rates"] = [block.mean(axis=0).tolist() for block in np.split(b, cuts)]
    return state


def generate(state, query):
    """Use C only to select a precomputed block in the three-population comparator."""
    if "fixed" in state:
        return [row.copy() for row in state["fixed"]]

    import numpy as np

    block = 0
    if state["method"] == "poisson-abc":
        if not query.get("C"):
            raise ValueError("poisson-abc requires C at generation time")
        # Compare in the giver feature space. Only the block index transfers.
        target = np.log1p(np.mean(query["C"], axis=0))
        centers = np.asarray(state["centers"])
        if target.shape != centers.shape[1:]:
            raise ValueError("A and C must have the same feature width")
        block = np.argmin(np.linalg.norm(centers - target, axis=1))
    rng = np.random.default_rng(int(state["key"], 16))
    return rng.poisson(state["rates"][block], size=state["output_shape"]).tolist()


def predict(item, method, seed=0):
    """Convenience wrapper for trusted local tests on an unsplit worker input."""
    fields = ("A", "B", "anchor_block_sizes", "output_shape")
    support = {k: item[k] for k in fields if k in item}
    state = fit(support, method, seed)
    return generate(state, {"C": item.get("C"), "instruction": item.get("instruction")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("fit", "generate", "predict"), default="predict")
    parser.add_argument("--method", choices=METHODS, default="resample-b")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    packet = json.load(sys.stdin)
    if args.phase == "fit":
        result = fit(packet, args.method, args.seed)
    elif args.phase == "generate":
        result = generate(packet["state"], packet["query"])
    else:
        if "messages" in packet:
            # Exercise the frozen adapter interface locally without calling a provider.
            content = json.loads(packet["messages"][-1]["content"])
            packet = {**content["support"], **content["query"]}
        result = predict(packet, args.method, args.seed)
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
