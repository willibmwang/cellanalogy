"""Stage Jorstad et al. primate MTG nuclei using public CELLxGENE byte ranges.

Run with Python, anndata >=0.12, h5py, numpy, pandas, requests, scipy, and Rscript
(base R only). Use --offline to reconstruct from the cached RDS and HDF5 blocks.
Only the three species with public CELLxGENE assets contribute expression here.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import time

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import requests
from scipy.sparse import csr_matrix, vstack

ROOT = Path(__file__).resolve().parents[3] / "datasets"
CACHE = ROOT / "sources/mtg"
STAGE = ROOT / "staging"
SEED = 270127
CAP = 96
ASSAY = "10x 3' v3"
WIDTH = 320
STRIDE = 32
LABELS = {
    "human": "Human",
    "chimp": "Chimpanzee",
    "gorilla": "Gorilla",
    "marmoset": "Marmoset",
    "rhesus": "Rhesus macaque",
}
# Version, bytes and S3 ETag. Multipart ETags are validators, not content hashes.
ASSETS = {
    "human": (
        "224db6b4-2895-4c4e-8503-bb647fae9b29",
        3909304085,
        "607237a010e21f076923bf298f2491ea-467",
    ),
    "marmoset": (
        "c556b8e8-e348-49b9-b4da-08b05cd43350",
        485931181,
        "0e42dd389579aacfb26f38ebd9e7a7aa-58",
    ),
    "rhesus": (
        "261dd26f-1507-41a5-94e5-b96903de74a9",
        806159085,
        "88b528e8e1ffdaa67bfde99aaf13553a-97",
    ),
}
RDS = {
    "chimp_meta.RDS": "c8efdfd6cd424ceec6f6656657c0995f039ef14e336e8164d5965b9275c7ad40",
    "gorilla_meta.RDS": "b5c5bb9fa750017c2351e83a23ee4b96a3416e1cfce291371e716f2af3993dfd",
    "human_meta.RDS": "7048420892108258e0e32729b41d682274e27a7c09492b2f6339afad8d71d31c",
    "marmoset_meta.RDS": "eac192fb831e9b5a1594481bff560e9f1ba29bfc33d71c4acdd572048a7c3cbc",
    "rhesus_meta.RDS": "11a4cc0ffbada3037a0b685094b63f7af16c80c96ac822d06fe09fd70b64df82",
    "orthologous_genes.RDS": "d21c3e9adb87f1ac6c12d33623779b0596ff5b6d6ffe0668636dec1e4fdb7144",
}
RELEASE = "https://data.nemoarchive.org/publication_release/Great_Ape_MTG_Analysis/"
AUTHOR = "https://media.githubusercontent.com/media/AllenInstitute/Great_Ape_MTG/42e09296e1f759c4f1b31d4c52f40180607f4fed/data/"
CONVERT = """
for (x in c('human','rhesus','marmoset','chimp','gorilla')) {
 d=readRDS(paste0(x,'_meta.RDS'))
 w=data.frame(sample=as.character(d$sample_id),donor=as.character(d$donor),
  tech=as.character(d$tech),platform=as.character(d$species_tech),
  batch=as.character(d$dataset),cluster=as.character(d$cross_species_cluster))
 dest=gzfile(paste0(x,'.csv.gz'),'wt')
 write.csv(w,dest,row.names=FALSE)
 close(dest)
}
write.csv(readRDS('orthologous_genes.RDS'),'orthologs.csv',row.names=FALSE)
"""


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            sha.update(b)
    return sha.hexdigest()


def metadata(offline):
    """Author-provided cell identifiers, sampling strata and ortholog symbols."""
    CACHE.mkdir(exist_ok=True, parents=True)
    urls = {}
    for name, expected in RDS.items():
        path = CACHE / name
        url = RELEASE + name
        if name.endswith("_meta.RDS"):
            prefix = name.split("_")[0].capitalize()
            url = AUTHOR + prefix + "_Master_metadata_for_plots_and_sharing_12_16_21.RDS"
        if not path.exists():
            if offline:
                raise FileNotFoundError(path)
            temporary = path.with_suffix(".partial")
            subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(temporary), url], check=True)
            if digest(temporary) != expected:
                raise ValueError(f"Metadata version mismatch: {name}")
            temporary.replace(path)
        if digest(path) != expected:
            raise ValueError(f"Metadata version mismatch: {name}")
        urls[name] = {"url": url, "sha256": expected}
    subprocess.run(["Rscript", "--vanilla", "-"], input=CONVERT, text=True, cwd=CACHE, check=True)
    return urls


class HTTPFile(io.RawIOBase):
    """Pin CELLxGENE versions and cache HDF5 byte ranges on disk."""

    def __init__(self, species, offline, step=262144):
        version, self.size, self.etag = ASSETS[species]
        self.url = f"https://datasets.cellxgene.cziscience.com/{version}.h5ad"
        self.step = step
        self.cache = CACHE / species
        self.cache.mkdir(exist_ok=True, parents=True)
        self.ptr = 0
        self.session = requests.Session()
        self.offline = offline
        self.used = set()
        self.ahead = 1

    def seek(self, n, whence=0):
        self.ptr = [0, self.ptr, self.size][whence] + n
        return self.ptr

    def tell(self):
        return self.ptr

    def readable(self):
        return True

    def seekable(self):
        return True

    def close(self):
        self.session.close()
        super().close()

    def block(self, i):
        start = i * self.step
        n = self.ahead if (self.cache / f"{start-self.step}.{self.step}.block").exists() else 1
        end = min(self.size, start + n * self.step) - 1
        path = self.cache / f"{start}.{self.step}.block"
        self.used.add(path)
        if not path.exists() or path.stat().st_size != min(self.step, self.size - start):
            if self.offline:
                raise FileNotFoundError(path)
            headers = {"Range": f"bytes={start}-{end}", "If-Match": f'"{self.etag}"'}
            for k in range(5):
                try:
                    r = self.session.get(self.url, headers=headers, timeout=(15, 90))
                    r.raise_for_status()
                    if (
                        r.status_code != 206
                        or r.headers["Content-Range"] != f"bytes {start}-{end}/{self.size}"
                        or r.headers["ETag"].strip('"') != self.etag
                        or len(r.content) != end - start + 1
                    ):
                        raise ValueError("Unexpected version or partial byte range")
                    for pos in range(start, end + 1, self.step):
                        p = self.cache / f"{pos}.{self.step}.block"
                        p.write_bytes(r.content[pos - start : pos - start + self.step])
                    break
                except requests.RequestException:
                    if k == 4:
                        raise
                    time.sleep(2**k)
        return path.read_bytes()

    def readinto(self, b):
        n = 0
        while n < len(b) and self.ptr < self.size:
            index, start = divmod(self.ptr, self.step)
            out = self.block(index)[start : start + len(b) - n]
            if not out:
                raise IOError("Empty byte range")
            b[n : n + len(out)] = out
            self.ptr += len(out)
            n += len(out)
        return n


def eligible(d):
    return d.platform.str.endswith("_10x") & (d.batch != "AIBS_L5")


def shared_types(frames):
    pooled = pd.concat(frames.values(), ignore_index=True)
    rows = pooled.loc[eligible(pooled)]
    counts = pd.crosstab(rows.donor, rows.cluster)
    core = counts.columns[counts.min() >= 16]
    if counts.shape != (20, 57) or len(core) != 33 or len(rows) != 515958:
        raise ValueError("Unexpected MTG metadata coverage")
    return core


def plan(obs, core):
    """Greedy set cover over non-overlapping row windows, using only annotations.

    Aim for 16 nuclei for each of the 33 common types so these can serve as
    anchors. Only bins with at least 24 nuclei can serve as targets downstream.
    """
    rng = np.random.default_rng(SEED)
    selected = []
    for donor, group in obs.loc[eligible(obs)].groupby("donor", sort=True):
        first, last = group.index.min(), group.index.max()
        start = np.arange(first, last - WIDTH + 2, STRIDE)
        cell = obs.loc[first:last]
        include = (cell.donor == donor) & eligible(cell)
        count = np.r_[0, include.cumsum().values]
        start = start[count[start - first + WIDTH] - count[start - first] == WIDTH]
        onehot = pd.get_dummies(cell.cluster).reindex(columns=core, fill_value=0).astype(int)
        cum = np.vstack([np.zeros(len(core)), onehot.values.cumsum(0)])
        hist = cum[start - first + WIDTH] - cum[start - first]
        remain = np.full(len(core), 16.0)
        while remain.sum() > 0 and len(start):
            score = np.minimum(hist, remain).sum(1)
            choice = (score + rng.random(len(start)) * 1e-5).argmax()
            idx = int(start[choice])
            selected.append((idx, idx + WIDTH))
            remain = np.maximum(remain - hist[choice], 0)
            ok = np.abs(start - idx) >= WIDTH
            start, hist = start[ok], hist[ok]
        if remain.sum() > 0:
            raise ValueError("Insufficient cell coverage")
    return sorted(selected)


def validate_labels(source, obs):
    assays = np.asarray(ad.io.read_elem(source["obs"]["assay"]), dtype=str)
    if not (assays[eligible(obs).to_numpy()] == ASSAY).all():
        raise ValueError("Expected 10x 3' v3 in selected MTG strata")
    for field, col in [
        ("_index", "sample"),
        ("donor_id", "donor"),
        ("CrossSpeciesCluster", "cluster"),
    ]:
        labels = ad.io.read_elem(source["obs"][field])
        if not np.array_equal(np.asarray(labels, dtype=str), obs[col].to_numpy(dtype=str)):
            raise ValueError(f"Author and CELLxGENE metadata disagree on {field}")


def genes(raw, species):
    var = raw["var"]
    key = "gene" if "gene" in var else "feature_name"
    symbols = np.asarray(ad.io.read_elem(var[key]), dtype=str)
    ids = pd.Index(np.asarray(ad.io.read_elem(var["_index"]), dtype=str))
    if not ids.is_unique or len(symbols) != len(set(symbols)):
        raise ValueError("Ambiguous gene keys")
    result = pd.DataFrame({"symbol": symbols}, index=ids)
    mapping = pd.read_csv(CACHE / "orthologs.csv", keep_default_na=False, dtype=str)
    source = mapping[species + "_symbol"]
    if len(mapping) != 14260 or not source.is_unique or not mapping.human_symbol.is_unique:
        raise ValueError("Unexpected ortholog map")
    result["ortholog"] = result.symbol.map(dict(zip(source, mapping.human_symbol))).fillna("")
    return result


def extract(s, obs, intervals, offline):
    remote = HTTPFile(s, offline)
    location = "raw/X" if s == "human" else "X"
    pieces = []
    with remote, h5py.File(remote, "r") as source:
        validate_labels(source, obs)
        raw = source["raw"] if s == "human" else source
        var = genes(raw, s)
        d = raw["X"]
        if d.attrs["encoding-type"] != "csr_matrix" or tuple(d.attrs["shape"]) != (
            len(obs),
            len(var),
        ):
            raise ValueError("Unexpected count matrix layout")
        ptr = d["indptr"][:]
        remote.ahead = 4
        for lo, hi in intervals:
            cut = slice(ptr[lo], ptr[hi])
            vals = d["data"][cut]
            idx = d["indices"][cut]
            if not (np.isfinite(vals).all() and np.all(vals >= 0) and np.all(vals == np.floor(vals))):
                raise ValueError("Expected measured nonnegative integer counts")
            piece = csr_matrix(
                (vals.astype("int32"), idx, ptr[lo : hi + 1] - ptr[lo]),
                shape=(hi - lo, len(var)),
            )
            piece.check_format(full_check=True)
            pieces.append(piece)
    positions = np.concatenate([np.arange(lo, hi) for lo, hi in intervals])
    info = {
        "url": remote.url,
        "asset_bytes": remote.size,
        "asset_etag": remote.etag,
        "counts_path": location,
        "selected_ranges_zero_based_half_open": intervals,
        "range_size_bytes": remote.step,
        "range_sha256_by_byte_offset": {p.name.split(".")[0]: digest(p) for p in sorted(remote.used)},
    }
    return positions, vstack(pieces, format="csr"), var, info


def cap_positions(obs):
    rng = np.random.default_rng(SEED)
    keep = []
    for group in obs.groupby(["donor", "cluster"], sort=True).indices.values():
        keep.extend(group if len(group) <= CAP else rng.choice(group, CAP, replace=False))
    return np.sort(keep)


def stage(s, obs, core, offline):
    intervals = plan(obs, core)
    positions, matrix, var, info = extract(s, obs, intervals, offline)
    selected = obs.iloc[positions]
    keep = cap_positions(selected)
    source = selected.iloc[keep].copy()
    if not eligible(source).all() or not source["sample"].is_unique:
        raise ValueError("Invalid or repeated observations")
    donor = source.donor.astype(str)
    exposure = pd.crosstab(donor, source.cluster)
    if (
        len(exposure) != 3
        or exposure.reindex(columns=core, fill_value=0).min().min() < 16
        or exposure.max().max() > CAP
    ):
        raise ValueError("Insufficient donor coverage")
    annotations = pd.DataFrame(
        {
            "species": LABELS[s],
            "tissue": "middle temporal gyrus",
            "donor": donor,
            "batch": donor + "|" + source.batch.astype(str) + "|" + source.tech.astype(str),
            "cell_type": source.cluster.astype(str),
            "assay": ASSAY,
            "source_row": positions[keep],
        },
        index=source.index,
    )
    annotations.index = pd.Index(source["sample"].to_numpy(dtype=str))
    result = ad.AnnData(X=matrix[keep].tocsr(), obs=annotations, var=var)
    if np.any(result.X.sum(axis=1) <= 0):
        raise ValueError("Empty observations")
    STAGE.mkdir(parents=True, exist_ok=True)
    path = STAGE / f"mtg_{s}.h5ad"
    tmp = path.with_suffix(".partial")
    result.write_h5ad(tmp, compression="gzip", compression_opts=1)
    with h5py.File(tmp, "r") as check:
        if tuple(check["X"].attrs["shape"]) != result.shape:
            raise ValueError("H5AD shape mismatch")
    tmp.replace(path)
    info.update(
        {
            "species": LABELS[s],
            "h5ad": str(path.relative_to(ROOT)),
            "sha256": digest(path),
            "eligible_nuclei": int(eligible(obs).sum()),
            "range_selected_nuclei": len(selected),
            "nuclei": result.n_obs,
            "features": result.n_vars,
            "author_orthologs_found": int((var.ortholog != "").sum()),
            "unique_donors": len(exposure),
            "observed_types": len(exposure.columns),
            "types_with_24_per_donor": int((exposure.min() >= 24).sum()),
        }
    )
    print(s, result.shape, info["types_with_24_per_donor"], "target types", flush=True)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--species", nargs="+", choices=sorted(ASSETS), default=list(ASSETS))
    args = parser.parse_args()
    urls = metadata(args.offline)
    frames = {s: pd.read_csv(CACHE / (s + ".csv.gz"), dtype=str) for s in LABELS}
    core = shared_types(frames)
    index = CACHE / "provenance.json"
    report = {
        "title": "Comparative transcriptomics reveals human-specific cortical features",
        "doi": "10.1126/science.ade9516",
        "collection": "https://cellxgene.cziscience.com/collections/4dca242c-d302-4dba-a68f-4c61e7bad553",
        "metadata_and_mapping": urls,
        "seed": SEED,
        "cap_per_donor_type": CAP,
        "row_selection": "Use author species_tech ending _10x and exclude dataset AIBS_L5. Select nonoverlapping 320-row windows every 32 rows per donor, greedily covering the 33 types with at least 16 observations in all 20 metadata donors. Break ties and cap each retained donor and type using seeded draws without replacement. Require 24 per target donor downstream.",
        "annotation": "CrossSpeciesCluster equals the author cross_species_cluster. Verified exact source cell IDs and donors in row order. Verified all eligible cells annotated as 10x 3' v3 in CELLxGENE. The batch field combines donor, author dataset and original tech label.",
        "gene_alignment": "Symbols from gene in nonhuman CELLxGENE var, feature_name in human raw.var. Ortholog is the human symbol from the author map of 14,260 entries or empty if unmatched.",
        "limitations": [
            "Windows depend on annotations and storage order. Within-window random capping does not guarantee random sampling across the whole donor. This subset is unsuitable for estimating natural cell-type proportions.",
            "Only human, rhesus and marmoset have CELLxGENE expression assets in this release. Chimp and gorilla contribute only to the definition of the common metadata panel.",
            "Technical batches may include several runs. H19.30.001 and H19.30.002 also occur in GSE229169. Partition these donors jointly across studies.",
            "Ortholog coverage differs among species. Exclude empty orthologs before joining. The consensus taxonomy was defined using all species.",
            "SHA-256 values for downloaded byte ranges cover the HDF5 blocks read by this script, not entire external H5AD files.",
        ],
        "assets": json.loads(index.read_text())["assets"] if index.is_file() else {},
    }
    for s in args.species:
        report["assets"][s] = stage(s, frames[s], core, args.offline)
        tmp = index.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        tmp.replace(index)


if __name__ == "__main__":
    main()
