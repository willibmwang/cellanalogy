"""Stage subcutaneous 10x RNA nuclei from the Emont et al. white adipose atlas."""

import argparse
import json
from pathlib import Path

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import requests
from scipy import sparse

from alpha.sources.mtg import HTTPFile, digest

ROOT = Path(__file__).resolve().parents[3] / "datasets"
CACHE = ROOT / "sources/adipose"
STAGE = ROOT / "staging"
COLLECTION = "fe0e718d-2ee9-42cc-894b-0b490f437dfd"
ASSETS = {
    "human": (
        "dba721a5-b215-450a-bda5-0ad3ff5f9665",
        1324873289,
        "139901c6b66fec6bfa8dfd1f3cdabd0b-158",
    ),
    "mouse": (
        "9f2152ad-e7fe-4ba3-b584-fa6d3be4fde2",
        1447148473,
        "3c6bb446ba0f9520f3792d0abe842cb0-173",
    ),
}


class Remote(HTTPFile):
    def __init__(self, species, offline):
        version, self.size, self.etag = ASSETS[species]
        self.url = f"https://datasets.cellxgene.cziscience.com/{version}.h5ad"
        self.step = 262144
        self.cache = CACHE / species
        self.cache.mkdir(exist_ok=True, parents=True)
        self.ptr = 0
        self.session = requests.Session()
        self.offline = offline
        self.used = set()
        self.ahead = 4


def read_meta(f, s):
    keys = [
        "donor_id",
        "cell_type",
        "cell_type_ontology_term_id",
        "assay",
        "suspension_type",
        "tissue",
        "tissue_ontology_term_id",
        "biosample_id",
        "is_primary_data",
    ]
    if s == "mouse":
        keys += ["diet_type"]
    obs = pd.DataFrame({k: ad.io.read_elem(f["obs"][k]) for k in keys})
    return obs


SEED = 20261224
CAP = 96
WIDTH = {"mouse": 3072, "human": 1536}
DEPOTS = {"human": "UBERON:0002190", "mouse": "UBERON:0010410"}


def windows(obs, s):
    mask = obs.assay.eq("10x 3' v3") & obs.suspension_type.eq("nucleus") & obs.is_primary_data.eq(True)
    mask &= obs.tissue_ontology_term_id.eq(DEPOTS[s])
    if s == "mouse":
        mask &= obs.diet_type.eq("normal chow diet")
    subset = obs.loc[mask]
    if subset.donor_id.nunique() != {"human": 13, "mouse": 6}[s]:
        raise ValueError("Unexpected donor coverage")
    rng = np.random.default_rng(SEED)
    intervals = []
    for donor, group in subset.groupby("donor_id", observed=True, sort=True):
        idx = np.sort(group.index.to_numpy())
        if not np.all(np.diff(idx) == 1):
            raise ValueError(f"Noncontiguous observations for {s} donor {donor}")
        width = min(WIDTH[s], len(idx))
        lo = int(idx[0] + rng.integers(0, len(idx) - width + 1))
        intervals.append((lo, lo + width))
    return sorted(intervals)


def read_windows(h, intervals):
    raw = h["raw"]
    d = raw["X"]
    ptr = d["indptr"][:]
    pieces = []
    for lo, hi in intervals:
        region = slice(ptr[lo], ptr[hi])
        values = d["data"][region]
        indices = d["indices"][region]
        if not (
            np.isfinite(values).all()
            and np.all(values >= 0)
            and np.equal(np.floor(values), values).all()
            and values.max() <= np.iinfo("int32").max
        ):
            raise ValueError("Invalid integer counts in raw.X")
        matrix = sparse.csr_matrix(
            (values.astype("int32"), indices, ptr[lo : hi + 1] - ptr[lo]),
            shape=(hi - lo, int(d.attrs["shape"][1])),
        )
        matrix.check_format(full_check=True)
        pieces.append(matrix)
        print(f"Read rows {lo} through {hi-1}", flush=True)
    return sparse.vstack(pieces, format="csr")


LABELS = {
    "CL:0000136": "adipocyte",
    "CL:0000115": "endothelial cell",
    "CL:0002138": "endothelial cell of lymphatic vessel",
    "CL:0000235": "macrophage",
    "CL:0000576": "monocyte",
    "CL:0002334": "preadipocyte",
}


def stage(s, offline):
    with Remote(s, offline) as remote, h5py.File(remote, "r") as f:
        obs = read_meta(f, s)
        intervals = windows(obs, s)
        positions = np.concatenate([np.arange(a, b) for a, b in intervals])
        obs.index = pd.Index(ad.io.read_elem(f["obs"]["_index"]))
        var = ad.io.read_elem(f["raw/var"])
        matrix = read_windows(f, intervals)
        matched = obs.iloc[positions].copy()
        if (
            matrix.shape != (len(matched), len(var))
            or not var.index.is_unique
            or not obs.index.is_unique
        ):
            raise ValueError("Invalid or duplicate cell or feature indices")
        if not var.feature_biotype.eq("gene").all():
            raise ValueError("Unexpected feature biotype")
        if not set(matched.cell_type_ontology_term_id).issuperset(LABELS):
            raise ValueError("Missing mapped cell type")
        for key, name in LABELS.items():
            if not matched.loc[matched.cell_type_ontology_term_id == key, "cell_type"].eq(name).all():
                raise ValueError(f"Unexpected ontology mapping for {key}")
        groups = matched.groupby(
            ["donor_id", "cell_type_ontology_term_id"], sort=True, observed=True
        ).indices
        rng = np.random.default_rng(SEED)
        keep = []
        for key in sorted(groups):
            if key[1] not in LABELS:
                continue
            idx = groups[key]
            keep.extend(idx if len(idx) <= CAP else rng.choice(idx, CAP, replace=False))
        keep = np.sort(keep)
        rows = matched.iloc[keep]
        candidates = matrix[keep].tocsr()
        candidates.eliminate_zeros()
        if np.any(np.diff(candidates.indptr) == 0):
            raise ValueError("Empty nuclear profile")
        annotations = pd.DataFrame(
            {
                "species": s.capitalize(),
                "tissue": "subcutaneous adipose tissue",
                "donor": rows.donor_id.astype(str),
                "batch": rows.biosample_id.astype(str),
                "cell_type": rows.cell_type_ontology_term_id.astype(str),
                "assay": rows.assay.astype(str),
                "native_tissue": rows.tissue.astype(str),
                "suspension_type": "nucleus",
                "source_row": positions[keep],
            },
            index=rows.index.copy(),
        )
        if annotations.groupby("batch").donor.nunique().max() != 1:
            raise ValueError("Non-unique donor assignment")
        features = pd.DataFrame({"symbol": var.feature_name.astype(str)}, index=var.index.copy())
        ds = ad.AnnData(candidates, obs=annotations, var=features)
        path = STAGE / f"adipose_{s}.h5ad"
        interim = path.with_suffix(".partial")
        ds.write_h5ad(interim, compression="gzip", compression_opts=1)
        saved = ad.read_h5ad(interim)
        if (
            (ds.X != saved.X).nnz
            or not ds.obs_names.equals(saved.obs_names)
            or not ds.var_names.equals(saved.var_names)
        ):
            raise ValueError("Staged matrix failed round trip")
        interim.replace(path)
        print(f"{s} {ds.shape}, {ds.obs.donor.nunique()} donors", flush=True)
        return {
            "url": remote.url,
            "asset_bytes": remote.size,
            "asset_etag": remote.etag,
            "range_size_bytes": remote.step,
            "range_sha256_by_byte_offset": {
                p.name.split(".")[0]: digest(p) for p in sorted(remote.used)
            },
            "output_file": str(path.relative_to(ROOT)),
            "output_sha256": digest(path),
            "raw_rows": len(obs),
            "window_rows": len(positions),
            "staged_rows": ds.n_obs,
            "genes": ds.n_vars,
            "donors": ds.obs.donor.nunique(),
            "depot": DEPOTS[s],
            "window_width": WIDTH[s],
            "row_intervals_zero_based_half_open": intervals,
            "per_type_donor_counts": pd.crosstab(rows.cell_type_ontology_term_id, rows.donor_id).to_dict(
                orient="index"
            ),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Read cached CELLxGENE ranges without networking"
    )
    args = parser.parse_args()
    STAGE.mkdir(parents=True, exist_ok=True)
    report = {
        "title": "A single-cell atlas of human and mouse white adipose tissue",
        "publication": "https://doi.org/10.1038/s41586-022-04518-2",
        "full_text": "https://pmc.ncbi.nlm.nih.gov/articles/PMC9504827/",
        "collection": f"https://cellxgene.cziscience.com/collections/{COLLECTION}",
        "seed": SEED,
        "cap_per_donor_type": CAP,
        "selection": "Primary 10x 3' v3 nuclei only. Human subcutaneous adipose tissue and normal-chow mouse inguinal fat pad as matched by Emont et al. Draw a seeded contiguous window per donor, then sample without replacement by donor and CL type. Use exact shared CL identifiers supported by the task screen.",
        "labels": LABELS,
        "counts": "CSR integer counts from raw.X. No additional transformations.",
        "limitations": [
            "Mouse inguinal and human subcutaneous tissue correspond in the paper, with different native UBERON terms.",
            "CELLxGENE labels the assay 10x 3' v3. The authors report v3.1 for all nucleus libraries.",
            "The paper reports CellBender for mouse ambient RNA and a different human filter. The matrices retain released counts. No independent inference of correction status.",
            "Human donors span BMI groups. Normal chow mice exclude the high-fat-diet arm and represent six donors with inguinal samples.",
            "Windows may be sensitive to source ordering and do not support estimating tissue abundances.",
            "One mouse donor has multiple biosamples. Only donor_id counts for replication.",
            "Source checksums cover consumed byte ranges. ETags identify remote versions.",
        ],
        "samples": {s: stage(s, args.offline) for s in ASSETS},
    }
    final = CACHE / "provenance.json"
    tmp = final.with_suffix(".partial")
    tmp.write_text(json.dumps(report, indent=2) + "\n")
    tmp.replace(final)


if __name__ == "__main__":
    main()
