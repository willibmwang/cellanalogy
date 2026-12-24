"""Trusted host adapter. Give an isolated worker just one returned input object."""

import argparse
import json
from functools import lru_cache
from pathlib import Path

import anndata as ad
import numpy as np

from . import ROOT
from .episodes import QUOTAS


class Reader:
    def __init__(self, release=ROOT / "combined"):
        self.path = Path(release).resolve()
        self.data = ad.read_h5ad(self.path / "omnigenobench_alpha.h5ad")
        self.sources = {}
        self.cached = lru_cache(maxsize=128)(self._panel)
        for name in self.data.obs.source.unique():
            rows = self.data.obs[self.data.obs.source == name]
            self.sources[name] = dict(species=rows.species.iloc[0], assay=rows.assay.iloc[0])
        self.ids = self.data.var.feature_id.to_numpy()
        self.symbols = self.data.var.symbol.to_numpy()
        self.columns = {s: np.flatnonzero(self.data.var.source == s) for s in self.sources}

    def tasks(self):
        with (self.path / "episodes.jsonl").open() as f:
            yield from map(json.loads, f)

    def panel(self, task, side, size):
        """Fit only on visible anchors. Never select columns using C or D."""
        giver = side == 0
        source = task["giver" if giver else "receiver"]
        modality = task["modalities"][side]
        rows = task["A" if giver else "B"]
        return self.cached(source, modality, tuple(rows), size)

    def _panel(self, source, modality, rows, size):
        if modality == "rna":
            matrix = self.data.X
            cols = self.columns[source]
        else:
            matrix = self.data.obsm[modality]
            cols = np.arange(matrix.shape[1])
        if size and size < len(cols):
            anchor = matrix[list(rows)][:, cols]
            # Half broadly detected, half contrasting among the three visible types.
            boundaries = anchor.indptr[np.cumsum((0,) + QUOTAS)]
            hits = np.vstack(
                [
                    np.bincount(anchor.indices[a:b], minlength=len(cols))
                    for a, b in zip(boundaries, boundaries[1:])
                ]
            )
            detected = hits.sum(axis=0)
            totals = np.bincount(anchor.indices, weights=anchor.data, minlength=len(cols))
            spread = np.ptp(hits / np.array(QUOTAS)[:, None], axis=0)

            def select(priority, n):
                if not n:
                    return np.array([], dtype=int)
                cut = np.partition(priority, len(cols) - n)[len(cols) - n]
                keep = np.flatnonzero(priority >= cut)
                order = np.lexsort((cols[keep], -totals[keep], -detected[keep], -priority[keep]))
                return keep[order[:n]]

            top = select(detected, size // 2)
            spread[top] = -1
            rest = select(spread, size - len(top))
            cols = cols[np.concatenate([top, rest])]
        if modality == "rna":
            ids, names = self.ids[cols].tolist(), self.symbols[cols].tolist()
        else:
            ids = self.data.uns[modality + "_features"][cols].tolist()
            names = ids
        spec = dict(**self.sources[source], modality=modality, feature_ids=ids, feature_names=names)
        return spec, matrix, cols

    def model_input(self, task, features=64):
        giver, x, cols = self.panel(task, 0, features)
        receiver, y, dest = self.panel(task, 1, features)
        return dict(
            id=task["id"],
            track=task["track"],
            tissue=self.data.obs.tissue.iat[task["A"][0]],
            instruction="Generate eight new profiles of the population represented by C for "
            "the receiver donor in B. A and B contain the same three anchor types "
            "in the same block order. Use the receiver column order. Return only "
            "a JSON array of eight rows of nonnegative integer counts.",
            paired_anchors=task["track"] == "modality",
            anchor_block_sizes=list(QUOTAS),
            giver=giver,
            receiver=receiver,
            output_shape=[8, len(dest)],
            A=x[task["A"]][:, cols].toarray().tolist(),
            B=y[task["B"]][:, dest].toarray().tolist(),
            C=x[task["C"]][:, cols].toarray().tolist(),
        )

    def reference(self, task, features=64):
        """For the evaluator only. No reference is read to construct model_input."""
        _, y, cols = self.panel(task, 1, features)
        return y[task["D"]][:, cols].toarray()


def package(release, features=64):
    """Write one model-safe stream and a small ready-to-read example per direction."""
    import gzip

    reader = Reader(release)
    output = reader.path / "model_inputs"
    examples = output / "examples"
    examples.mkdir(parents=True, exist_ok=False)
    seen = set()
    count = 0
    with (output / "inputs.jsonl.gz").open("xb") as stream:
        with gzip.GzipFile(filename="", mode="wb", compresslevel=2, fileobj=stream, mtime=0) as f:
            for task in reader.tasks():
                item = reader.model_input(task, features)
                f.write((json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n").encode())
                count += 1
                mod1, mod2 = task["modalities"]
                key = f"{task['giver']}_{mod1}_to_{task['receiver']}_{mod2}"
                if key not in seen:
                    seen.add(key)
                    (examples / (key + ".json")).write_text(json.dumps(item) + "\n")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=ROOT / "combined")
    parser.add_argument("--id", help="Defaults to the first task")
    parser.add_argument("--features", type=int, default=64, help="0 selects every native feature")
    args = parser.parse_args()
    if args.features < 0:
        parser.error("Feature count must be nonnegative")
    reader = Reader(args.release)
    for task in reader.tasks():
        if args.id is None or task["id"] == args.id:
            print(json.dumps(reader.model_input(task, args.features), allow_nan=False))
            return
    parser.error("No such episode")


if __name__ == "__main__":
    main()
