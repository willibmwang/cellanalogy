"""Build paired Open Problems BMMC alpha files from public processed counts.

Default: CITE-seq, site 1, all three donors, one seeded window per batch.
Run with --source multiome to build a separate RNA/ATAC sample.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import time

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import requests
from scipy import sparse


ROOT = Path(__file__).resolve().parents[3] / "datasets"
SOURCE = ROOT / "sources" / "bmmc"
OUTPUT = ROOT / "staging"
PREFIX = "https://openproblems-bio.s3.amazonaws.com/public/post_competition/"
SOURCES = {
    "cite": (624784352, "edfd3b45c98d17ab25ee84a056598efa-75"),
    "multiome": (3116868580, "3ad06d5522d20de46a995bd03017082b-372"),
}
SEED = 20261224
WINDOW = {"cite": 768, "multiome": 512}
CAP = 96


class PartialFile(io.RawIOBase):
    """Read version-checked H5AD ranges. Cache only blocks needed for this alpha."""

    def __init__(self, name):
        super().__init__()
        self.size, self.etag = SOURCES[name]
        self.url = PREFIX + f"openproblems_bmmc_{name}_complete.h5ad"
        self.cache = SOURCE / f".{name}_hdf5"
        self.cache.mkdir(exist_ok=True, parents=True)
        self.pos = 0
        self.session = requests.Session()
        self.blocks = {}
        record = SOURCE / "provenance.json"
        previous = json.loads(record.read_text()) if record.exists() else {}
        self.hashes = previous.get(name, {}).get("source", {}).get("range_sha256", {})
        self.chunk = 65536

    def close(self):
        self.session.close()
        super().close()

    def tell(self):
        return self.pos

    def seek(self, n, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + n
        return self.pos

    def get(self, n):
        if n in self.blocks:
            return self.blocks[n]
        start = self.chunk * n
        stop = min(start + self.chunk, self.size)
        path = self.cache / f"{n}.bin"
        if path.exists() and path.stat().st_size == stop - start:
            data = path.read_bytes()
        else:
            headers = {"Range": f"bytes={start}-{stop - 1}", "If-Match": f'"{self.etag}"'}
            for i in range(5):
                try:
                    r = self.session.get(self.url, headers=headers, timeout=(8, 45))
                    r.raise_for_status()
                    if (
                        r.status_code != 206
                        or len(r.content) != stop - start
                        or r.headers["ETag"].strip('"') != self.etag
                        or r.headers["Content-Range"] != f"bytes {start}-{stop - 1}/{self.size}"
                    ):
                        raise ValueError("Unexpected S3 response")
                    data = r.content
                    path.write_bytes(data)
                    break
                except requests.RequestException:
                    if i == 4:
                        raise
                    time.sleep(1 << i)
        if str(n) in self.hashes and hashlib.sha256(data).hexdigest() != self.hashes[str(n)]:
            raise ValueError(f"Cached or downloaded block {n} fails its published checksum")
        self.blocks[n] = data
        return data

    def readinto(self, b):
        end = min(self.pos + len(b), self.size)
        used = 0
        while self.pos < end:
            block, offset = divmod(self.pos, self.chunk)
            length = min(end - self.pos, self.chunk - offset)
            b[used : used + length] = self.get(block)[offset : offset + length]
            self.pos += length
            used += length
        return used


def labels(group, name):
    codes = group[name][:]
    if np.min(codes) < 0:
        raise ValueError(f"Missing label in {name}")
    return group["__categories"][name].asstr()[:][codes]


def sample(h, name, window, sites):
    batch = labels(h["obs"], "batch")
    donor = labels(h["obs"], "DonorNumber")
    cell_type = labels(h["obs"], "cell_type")
    feature_type = labels(h["var"], "feature_types")
    features = h["var/_index"].asstr()[:]
    layer = h["layers/counts"]
    indptr = layer["indptr"][:]
    views, rows, selections = [], [], []
    for i, label in enumerate(sorted(set(batch))):
        site = label.split("d")[0]
        if site not in sites:
            continue
        idx = np.flatnonzero(batch == label)
        if np.any(np.diff(idx) != 1):
            raise ValueError(f"Source batch {label} is no longer contiguous")
        length = min(window, len(idx))
        rng = np.random.default_rng(SEED + i)
        first = int(idx[0] + rng.integers(0, len(idx) - length + 1))
        last = first + length
        selection = slice(first, last)
        values = slice(indptr[first], indptr[last])
        counts = sparse.csr_matrix(
            (layer["data"][values], layer["indices"][values], indptr[first : last + 1] - indptr[first]),
            shape=(length, len(features)),
        )
        counts.check_format(full_check=True)
        if (
            not np.isfinite(counts.data).all()
            or (counts.data < 0).any()
            or not np.equal(counts.data, np.floor(counts.data)).all()
        ):
            raise ValueError("Expected nonnegative integer counts")
        names = h["obs/_index"].asstr()[selection]
        types = cell_type[selection]
        meta = pd.DataFrame(
            {
                "species": "Human",
                "tissue": "bone marrow",
                "donor": donor[selection],
                "batch": label,
                "site": site,
                "cell_type": types,
                "assay": "CITE-seq" if name == "cite" else "10x Multiome",
            },
            index=names,
        )
        if meta["donor"].nunique() != 1 or not meta.index.is_unique:
            raise ValueError("Unexpected donor mixture or duplicate barcodes")
        keep = []
        for t in sorted(set(types)):
            subset = np.flatnonzero(types == t)
            keep.extend(rng.choice(subset, size=min(CAP, len(subset)), replace=False))
        keep.sort()
        views.append(counts[keep])
        rows.append(meta.iloc[keep])
        selections.append(dict(batch=label, start=first, stop=last, retained=len(keep)))
    data = sparse.vstack(views, format="csr").astype(np.int32)
    obs = pd.concat(rows, verify_integrity=True)
    if obs["donor"].nunique() < 3:
        raise ValueError("Fewer than three distinct donors")
    target = "protein" if name == "cite" else "atac"
    rna = feature_type == "GEX"
    second = feature_type == ("ADT" if name == "cite" else "ATAC")
    if not rna.any() or not second.any() or not (rna | second).all():
        raise ValueError(f"Unexpected feature types {set(feature_type)}")
    var = pd.DataFrame({"symbol": features[rna]}, index=features[rna])
    result = ad.AnnData(data[:, rna].tocsr(), obs=obs, var=var)
    if not result.var_names.is_unique:
        result.var_names_make_unique()
    result.obsm[target] = data[:, second].tocsr()
    result.uns[target + "_features"] = ad.utils.make_index_unique(pd.Index(features[second])).to_numpy()
    return result, target, selections


def build(name, window, sites):
    with PartialFile(name) as remote, h5py.File(remote, "r") as h:
        result, target, windows = sample(h, name, window, sites)
        source_meta = {
            "url": remote.url,
            "etag": remote.etag,
            "bytes": remote.size,
            "block_bytes": remote.chunk,
            "range_sha256": {
                n: hashlib.sha256(block).hexdigest() for n, block in sorted(remote.blocks.items())
            },
        }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT / f"bmmc_{name}.h5ad"
    result.write_h5ad(path, compression="gzip")
    test = ad.read_h5ad(path)
    if (
        not test.obs_names.equals(result.obs_names)
        or not test.var_names.equals(result.var_names)
        or (test.X != result.X).nnz
        or (test.obsm[target] != result.obsm[target]).nnz
        or not np.array_equal(test.uns[target + "_features"], result.uns[target + "_features"])
    ):
        raise ValueError("Round-trip failed")
    ledger = SOURCE / "provenance.json"
    provenance = json.loads(ledger.read_text()) if ledger.exists() else {}
    provenance[name] = {
        "study": "https://proceedings.mlr.press/v176/lance22a.html",
        "source": source_meta,
        "layer": "layers/counts",
        "seed": SEED,
        "sampling": "One contiguous window per batch, random start using NumPy default_rng(seed + sorted batch index). Within that window sample each type without replacement to the cap. Both measurements retain the same rows.",
        "sites": sites,
        "window": window,
        "cap_per_batch_type": CAP,
        "windows": windows,
        "cells": result.n_obs,
        "donors": int(result.obs["donor"].nunique()),
        "cell_types": int(result.obs["cell_type"].nunique()),
        "rna_features": result.n_vars,
        f"{target}_features": result.obsm[target].shape[1],
        "output": str(path.relative_to(ROOT)),
        "output_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "caveats": [
            "Contiguous source windows may preserve row-order effects. Counts of eligible templates must be recomputed on retained cells.",
            "Fine cell labels may expose measurement targets. Mask labels and cell identifiers in worker views.",
            "Repeated sites for one donor count once. Keep each donor in a single split.",
            "CITE-seq and Multiome measure separate cells. Pair features only within a file.",
        ],
    }
    ledger.write_text(json.dumps(provenance, indent=2) + "\n")
    print(path.name, result.shape, target, result.obsm[target].shape)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=SOURCES, default="cite")
    parser.add_argument("--window", type=int)
    parser.add_argument("--sites", nargs="+", choices=["s1", "s2", "s3", "s4"], default=["s1"])
    args = parser.parse_args()
    build(args.source, args.window or WINDOW[args.source], args.sites)
