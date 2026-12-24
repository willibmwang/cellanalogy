"""Screen Joseph et al. 2021 prostate cells for independent matched donors."""

from pathlib import Path
import json
import requests
import h5py
import pandas as pd
import anndata as ad
import numpy as np
from alpha.sources.mtg import HTTPFile, digest

ASSETS = {
    "human": (
        "e6b9fd9a-030a-4a57-86f1-e7445ec74cac",
        1293394064,
        "ff341a2080adb449d6c83c49d9a35b76-155",
    ),
    "mouse": ("b27e58ce-e875-4927-9e8c-cff7ed7b47ee", 907256848, "4d69ae00316048859184c197538737a1-109"),
}
ROOT = Path(__file__).resolve().parents[3] / "datasets"
CACHE = ROOT / "sources" / "prostate"
STAGE = ROOT / "staging"


class Atlas(HTTPFile):
    def __init__(self, species, offline=False):
        version, self.size, self.etag = ASSETS[species]
        self.url = f"https://datasets.cellxgene.cziscience.com/{version}.h5ad"
        self.step = 262144
        self.cache = CACHE / species
        self.cache.mkdir(exist_ok=True, parents=True)
        self.ptr = 0
        self.session = requests.Session()
        self.offline = offline
        self.used = set()
        self.ahead = 1


LABELS = ["CL:0002340", "CL:0002341", "CL:0002399", "CL:2000059"]
SEED = 20261224
CAP = 48


def select(df):
    rand = np.random.default_rng(SEED)
    groups = df[df.cell_type_ontology_term_id.isin(LABELS)].groupby(
        ["donor_id", "cell_type_ontology_term_id"]
    )
    out = []
    for (donor, label), group in groups:
        ids = group.index.to_numpy()
        if len(ids) < (10 if label == "CL:0002399" else 24):
            raise ValueError("Under quota")
        out.extend(rand.choice(ids, size=min(len(ids), CAP), replace=False))
    if len(groups) != 12:
        raise ValueError("Unexpected donor/type groups")
    return np.sort(out)


def prefetch(d, pointer, ids, handle):
    """Request compressed HDF5 chunks for selected counts in parallel."""
    from concurrent.futures import ThreadPoolExecutor

    blocks = set()
    for name in ("data", "indices"):
        vec = d[name]
        width = vec.chunks[0]
        chunks = set()
        for j in ids:
            chunks.update(range(int(pointer[j]) // width, (int(pointer[j + 1]) - 1) // width + 1))
        for chunk in sorted(chunks):
            info = vec.id.get_chunk_info_by_coord((chunk * width,))
            blocks.update(
                range(
                    info.byte_offset // handle.step,
                    (info.byte_offset + info.size - 1) // handle.step + 1,
                )
            )
    print("blocks", len(blocks), flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(handle.block, sorted(blocks)):
            pass


SAMPLES = {
    "human": {
        "D17PrPzF_Via",
        "D17PrTzF_Via",
        "D27PrPzF_Via",
        "D27PrTzF_Via",
        "D35PrPzF_Via",
        "D35PrTzF_Via",
    },
    "mouse": {"musAd001_PrF", "musAd002_PrF", "musAd003_PrF_St"},
}
MATRICES = {
    "human": ("GSE172357-GPL18573", "6a04ce5a4a37fb9c7922967b0ae5f9184a109487b79be44579a178de30fe0255"),
    "mouse": ("GSE173096-GPL19057", "e3ead14783f28d7e1be098f82d4cf28f25f6bccaf47f2d58dc8aa76e1346623d"),
}


def sample_sheet(s, offline):
    """Confirm subject, tissue, chemistry and pooling from the matching GEO sample table."""
    import csv, gzip

    archive, expected = MATRICES[s]
    path = CACHE / (archive + ".txt.gz")
    url = f"https://ftp.ncbi.nlm.nih.gov/geo/series/{archive[:6]}nnn/{archive[:9]}/matrix/{archive}_series_matrix.txt.gz"
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        path.write_bytes(response.content)
    if digest(path) != expected:
        raise ValueError("Unexpected GEO metadata version")
    with gzip.open(path, "rt") as f:
        data = [r for r in csv.reader(f, delimiter="\t") if r and r[0].startswith("!Sample_")]
    rows = [
        r[1:]
        for r in data
        if r[0] in {"!Sample_title", "!Sample_geo_accession", "!Sample_characteristics_ch1"}
    ]
    picked = {}
    for title, gsm, *features in zip(*rows):
        sample = title.split(" ")[0]
        if sample not in SAMPLES[s]:
            continue
        required = {"10x library type: 3'GEXv2"}
        if s == "mouse":
            required.update(["number of mice pooled: 1", "tissue: prostate"])
        else:
            required.add("patient phenotype: Donor (Normal)")
        if not required.issubset(features):
            raise ValueError("Sample metadata mismatch")
        picked[sample] = gsm
    if set(picked) != SAMPLES[s]:
        raise ValueError("Missing selected GEO samples")
    return dict(samples=picked, source=url, sha256=expected)


def participants(data, s):
    cols = [
        "donor_id",
        "assay",
        "tissue",
        "disease",
        "cell_type",
        "cell_type_ontology_term_id",
        "suspension_type",
        "Sample",
        "Population",
        "is_primary_data",
    ]
    obs = pd.DataFrame({k: np.asarray(ad.io.read_elem(data["obs"][k]), dtype=str) for k in cols})
    regions = {
        "human": ["peripheral zone of prostate", "transition zone of prostate"],
        "mouse": ["prostate gland"],
    }
    eligible = (
        (obs.assay == "10x 3' v2")
        & (obs.disease == "normal")
        & obs.tissue.isin(regions[s])
        & (obs.suspension_type == "cell")
        & (obs.is_primary_data == "True")
    )
    frame = obs.loc[eligible]
    if set(frame.Sample) != SAMPLES[s] or frame.donor_id.nunique() != 3:
        raise ValueError("Unexpected primary samples or donors")
    if not all(x.startswith(y) for x, y in zip(frame.Sample, frame.donor_id)):
        raise ValueError("Sample and donor mismatch")
    return frame


def extract(data, ids, h):
    from scipy.sparse import csr_matrix

    d = data["raw/X"]
    if d.attrs["encoding-type"] != "csr_matrix":
        raise ValueError("Expected CSR raw counts")
    ptr = d["indptr"][:]
    prefetch(d, ptr, ids, h)
    val, idx, end = [], [], [0]
    for j in ids:
        a, b = ptr[j : j + 2]
        val.append(d["data"][a:b])
        idx.append(d["indices"][a:b])
        end.append(end[-1] + int(b - a))
    counts = np.concatenate(val)
    if (
        not np.isfinite(counts).all()
        or np.any(counts < 0)
        or np.any(np.floor(counts) != counts)
        or np.max(counts) > np.iinfo("int32").max
    ):
        raise ValueError("Invalid count data")
    result = csr_matrix(
        (counts.astype("int32"), np.concatenate(idx), np.asarray(end)),
        shape=(len(ids), d.attrs["shape"][1]),
    )
    result.eliminate_zeros()
    result.check_format(full_check=True)
    if np.any(np.diff(result.indptr) == 0):
        raise ValueError("Empty expression rows")
    return result


def stage(s, offline):
    sheet = sample_sheet(s, offline)
    with Atlas(s, offline) as h, h5py.File(h, "r") as data:
        frame = participants(data, s)
        counts = frame.groupby(["cell_type_ontology_term_id", "donor_id"]).size().unstack(fill_value=0)
        ids = select(frame)
        part = frame.loc[ids]
        row_names = np.asarray(ad.io.read_elem(data["obs/_index"]), dtype=str)[ids]
        col_names = np.asarray(ad.io.read_elem(data["raw/var/_index"]), dtype=str)
        symbol = np.asarray(ad.io.read_elem(data["raw/var/feature_name"]), dtype=str)
        if not np.all(np.asarray(ad.io.read_elem(data["raw/var/feature_biotype"]), dtype=str) == "gene"):
            raise ValueError("Unexpected feature modality")
        x = extract(data, ids, h)
    obs = pd.DataFrame(
        dict(
            species=s.capitalize(),
            tissue="prostate gland",
            donor=part.donor_id.to_numpy(),
            batch=part.Sample.to_numpy(),
            cell_type=part.cell_type_ontology_term_id.to_numpy(),
            assay=part.assay.to_numpy(),
            source_tissue=part.tissue.to_numpy(),
        ),
        index=row_names,
    )
    var = pd.DataFrame({"symbol": symbol}, index=col_names)
    if not obs.index.is_unique or not var.index.is_unique:
        raise ValueError("Duplicated keys")
    result = ad.AnnData(x, obs=obs, var=var)
    STAGE.mkdir(exist_ok=True, parents=True)
    path = STAGE / f"prostate_{s}.h5ad"
    tmp = path.with_suffix(".partial")
    result.write_h5ad(tmp, compression="gzip", compression_opts=1)
    check = ad.read_h5ad(tmp)
    if (
        (check.X != x).nnz
        or not check.obs_names.equals(result.obs_names)
        or not check.var_names.equals(result.var_names)
    ):
        raise ValueError("Roundtrip failed")
    tmp.replace(path)
    return dict(
        url=h.url,
        etag=h.etag,
        size=h.size,
        source_sheet=sheet,
        block_size=h.step,
        range_sha256_by_offset={p.name.split(".")[0]: digest(p) for p in sorted(h.used)},
        eligible_cells=len(frame),
        counts_by_cell_type=counts.to_dict(orient="index"),
        cells=result.n_obs,
        genes=result.n_vars,
        donors=3,
        output=str(path.relative_to(ROOT)),
        output_sha256=digest(path),
    )


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True, parents=True)
    report = dict(
        doi="10.1002/path.5751",
        collection="https://cellxgene.cziscience.com/collections/4b54248f-2165-477c-a027-dd55082e8818",
        data="CZ CELLxGENE Discover all-cell H5ADs, raw.X counts, raw.var identifiers and symbols.",
        selection="Primary normal whole cells, 10x 3-prime v2 only. Match exact Cell Ontology IDs with at least 10 cells in all six donors, three types with at least 24. Sample independently within donor and type, without replacement.",
        seed=SEED,
        cap_per_donor_type=CAP,
        labels=LABELS,
        limitations=[
            "Human data combine peripheral and transition zone samples within donor. GEO describes dissection of the transition zone together with urethra. Mouse samples combine lobes. Explicitly urethral samples and cell types are excluded.",
            "Human collagenase digestion differed from the mouse cold protease preparation. One mouse sample used CD326-negative enrichment. Species and these technical differences cannot be disentangled.",
            "Each species has exactly three donors. CD1c-positive myeloid dendritic cells have just 10 cells in one mouse and can serve only as the 10-cell anchor.",
        ],
    )
    for s in ASSETS:
        report[s] = stage(s, args.offline)
        print(s, report[s]["cells"], report[s]["genes"], flush=True)
    path = CACHE / "provenance.json"
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
