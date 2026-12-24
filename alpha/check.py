"""Independently compare the combined release to every staged count matrix."""

import argparse
import gzip
from itertools import zip_longest
import json
from pathlib import Path

import numpy as np

from . import ROOT
from .build import checksum, read_source, OBS
from .export import Reader
from .storage import version_of
from .verify import verify, require


def check(root, version=None):
    path = root / "combined"
    if version and version_of(path) != version:
        path = root / "releases" / version
    path = path.resolve()
    card = json.loads((path / "manifest.json").read_text())
    for filename, expected in card["files"].items():
        require(checksum(path / filename) == expected, f"Checksum mismatch for {filename}")
    reader = Reader(path)
    data = reader.data
    require(data.n_obs == card["cells"], "Cell count mismatch")
    require(data.obs_names.is_unique and data.var_names.is_unique, "Duplicate IDs")
    require(set(card["sources"]) == set(data.obs.source), "Unlisted sources")
    for name, info in card["sources"].items():
        staged = root / "staging" / (name + ".h5ad")
        require(checksum(staged) == info["staged_sha256"], f"Staging changed for {name}")
        source, mod = read_source(staged)
        rows = np.flatnonzero(data.obs.source == name)
        cols = reader.columns[name]
        idx = source.obs_names.get_indexer(data.obs_names[rows])
        require(np.all(idx >= 0), f"Missing row in {name}")
        require(
            np.array_equal(source.obs.iloc[idx][OBS].values, data.obs.iloc[rows][OBS].values),
            "Metadata drift",
        )
        require(np.array_equal(source.var_names, data.var.feature_id.iloc[cols]), "RNA features drift")
        view = data.X[rows]
        expected = source.X[idx]
        require(view.nnz == expected.nnz and (view[:, cols] != expected).nnz == 0, "RNA count mismatch")
        if mod:
            require(np.array_equal(np.flatnonzero(data.obs["has_" + mod]), rows), "Wrong modality mask")
            require(
                np.array_equal(source.uns[mod + "_features"], data.uns[mod + "_features"]),
                "Modality features drift",
            )
            x, y = data.obsm[mod], source.obsm[mod][idx]
            require(x.nnz == y.nnz and (x[rows] != y).nnz == 0, "Modality count mismatch")
        print(f"{name} verified {len(rows):,} rows", flush=True)
    for key, value in verify(data, reader.tasks()).items():
        require(card[key] == value, f"Release summary mismatch for {key}")
    if "model_features" in card:
        with gzip.open(path / "model_inputs" / "inputs.jsonl.gz", "rt") as f:
            checked = set()
            for task, item in zip_longest(reader.tasks(), map(json.loads, f)):
                require(task and item and item["id"] == task["id"], "Worker stream lost alignment")
                require(
                    not set(item) & {"D", "target", "anchors", "donor", "cell_type", "batch"},
                    "Organizer field in model input",
                )
                size = card["model_features"]
                widths = [len(item[k]["feature_ids"]) for k in ("giver", "receiver")]
                require(
                    item["output_shape"] == [8, widths[1]] and all(0 < w <= size for w in widths),
                    "Worker shape mismatch",
                )
                for k, n in zip("ABC", [32, 32, 16]):
                    require(
                        len(item[k]) == n and all(len(row) == widths[int(k == "B")] for row in item[k]),
                        "Input shape mismatch",
                    )
                direction = (task["giver"], task["receiver"], *task["modalities"])
                if direction not in checked:
                    require(reader.model_input(task, size) == item, "Model input mismatch")
                    require(
                        list(reader.reference(task, size).shape) == item["output_shape"],
                        "Hidden shape mismatch",
                    )
                    checked.add(direction)
            require(len(checked) == len(card["directions"]), "Missing examples")
    print(f"Verified {card['version']} with {card['episodes']:,} episodes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--version")
    args = parser.parse_args()
    check(args.root, args.version)
