"""Extract measured lung counts from pinned CELLxGENE Tabula studies.

Run with no arguments to retrieve the three lung H5ADs and stage the alpha
subsets. Inputs stay outside the repository. Use --offline to forbid downloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
import time

import anndata as ad
import numpy as np
import pandas as pd
import requests
from scipy import sparse

ROOT = Path(__file__).resolve().parents[3] / "datasets"
SOURCE = ROOT / "sources" / "tabula"
STAGE = ROOT / "staging"
CAP = 96
SEED = 20261224
STUDIES = {
    "lemur": dict(
        name="Microcebus",
        species="Mouse lemur",
        assay="10x 3' v2",
        doi="10.1038/s41586-025-09113-9",
        collection="a137437b-d284-4a27-b1e9-36958a8f92c1",
        version="af24ba8a-0c53-4aa6-b7c8-cf1bfec15b41",
        size=247278244,
        sha256="92ea1e643ff2ae53f1bafcbd318cc028a508d9e376361c10e22f8bd2fb5b206a",
    ),
    "mouse": dict(
        name="Muris",
        species="Mouse",
        assay="10x 3' v2",
        doi="10.1038/s41586-020-2496-1",
        collection="0b9d8a04-bb9d-44da-aa27-705bb65b54eb",
        version="e67a08e2-96fc-4244-b8a3-fca092b22f77",
        size=302277742,
        sha256="406374e0dce32f10d7c3757f2b1c81fc5ae307b97db8ebdb9787938eef997351",
    ),
    "human": dict(
        name="Sapiens",
        species="Human",
        assay="10x 3' v3",
        doi="10.1126/science.abl4896",
        collection="e5f58829-1a66-40b5-a624-9046778e74f5",
        version="fddf43a3-b7c8-49e9-ac0a-5e24b390849f",
        size=3196847981,
        sha256="fc804117a0beadbe1c8aae5e778b8d984f655c9e22280038b32813ee0d916a8f",
    ),
}


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def retrieve(spec, offline, *, directory=None):
    path = (SOURCE if directory is None else directory) / f"{spec['name']}.h5ad"
    url = f"https://datasets.cellxgene.cziscience.com/{spec['version']}.h5ad"
    candidate = path if path.exists() else path.with_suffix(".downloading")
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        # Byte ranges keep retry costs small for the human asset.
        with requests.Session() as session, candidate.open("ab") as stream:
            while stream.tell() < spec["size"]:
                start = stream.tell()
                end = min(spec["size"], start + (16 << 20)) - 1
                headers = {"Range": f"bytes={start}-{end}"}
                for attempt in range(5):
                    try:
                        r = session.get(url, headers=headers, timeout=(15, 120))
                        r.raise_for_status()
                        expected = f"bytes {start}-{end}/{spec['size']}"
                        if (
                            r.status_code != 206
                            or r.headers.get("Content-Range") != expected
                            or len(r.content) != end + 1 - start
                        ):
                            raise ValueError(f"Invalid byte range for {url}")
                        stream.write(r.content)
                        break
                    except requests.RequestException:
                        if attempt == 4:
                            raise
                        time.sleep(2**attempt)
    if candidate.stat().st_size != spec["size"] or checksum(candidate) != spec["sha256"]:
        raise ValueError(f"Source size or SHA-256 mismatch for {candidate}")
    if candidate != path:
        candidate.replace(path)
    return path, url


def select(obs, spec):
    """Keep source row order after a seeded draw per donor and ontology term."""
    mask = obs["tissue_ontology_term_id"].eq("UBERON:0002048") & obs["assay"].eq(spec["assay"])
    counts = {"total": len(obs), "lung_10x_3prime": int(mask.sum())}
    donor = obs["donor_id"].astype("string").fillna("")
    cl = obs["cell_type_ontology_term_id"].astype("string").fillna("")
    mask &= ~donor.str.contains("/", regex=False)
    mask &= ~donor.str.lower().isin(["", "unknown", "pooled", "na", "nan"])
    counts["unpooled_donor"] = int(mask.sum())
    mask &= cl.str.fullmatch(r"CL:[0-9]{7}") & cl.ne("CL:0000000")
    counts["specific_ontology_id"] = int(mask.sum())
    if spec["name"] == "Microcebus":
        mask &= obs["possibly_contaminated_barcode_10x"].eq("False")
        mask &= obs["mix_hybrid"].eq("unassigned")
    counts["after_qc"] = int(mask.sum())
    if not mask.any():
        raise ValueError(f"No eligible observations in {spec['name']}")
    positions = np.flatnonzero(mask.to_numpy(dtype=bool))
    grouped = obs.iloc[positions].groupby(
        ["donor_id", "cell_type_ontology_term_id"], sort=True, observed=True
    )
    rng = np.random.default_rng(SEED)
    keep = []
    for key in sorted(grouped.indices):
        group = positions[grouped.indices[key]]
        keep.extend(group if len(group) <= CAP else rng.choice(group, CAP, replace=False))
    chosen = np.sort(keep)
    counts["donor_cell_type_groups"] = len(grouped)
    counts["selected"] = len(chosen)
    return chosen, counts


def stage(slug, offline):
    spec = STUDIES[slug]
    path, url = retrieve(spec, offline)
    original = ad.read_h5ad(path, backed="r")
    try:
        chosen, counts = select(original.obs, spec)
        part = original.obs.iloc[chosen]
        donor = part["donor_id"].astype(str)
        run_key = "10X_run" if "10X_run" in part else "donor_id"
        obs = pd.DataFrame(
            {
                "species": spec["species"],
                "tissue": "lung",
                "donor": donor,
                "batch": part[run_key].astype(str),
                "cell_type": part["cell_type_ontology_term_id"].astype(str),
                "assay": part["assay"].astype(str),
            },
            index=part.index.copy(),
        )
        if original.raw is None:
            raise ValueError("Expected raw.X counts in the pinned atlas")
        var = original.raw.var
        # Preserve native IDs. Match orthologues separately across species.
        genes = var["feature_biotype"].eq("gene").to_numpy()
        symbols = var.loc[genes, "feature_name"].astype(str)
        var_out = pd.DataFrame({"symbol": symbols}, index=symbols.index.copy())
        matrix = sparse.csr_matrix(original.raw.X[chosen, :])[:, genes]
    finally:
        original.file.close()
    if obs.isna().any().any() or var_out.isna().any().any():
        raise ValueError("Unexpected missing cell or feature annotations")
    if obs.groupby("batch", observed=True).donor.nunique().max() > 1:
        raise ValueError("Batch identifiers should be local to a single donor")
    if not obs.index.is_unique or not var_out.index.is_unique:
        raise ValueError("Non-unique cell or feature IDs")
    values = matrix.data
    if (
        not np.isfinite(values).all()
        or np.any(values < 0)
        or not np.equal(values, np.floor(values)).all()
        or values.max() > np.iinfo(np.int32).max
    ):
        raise ValueError("Expected nonnegative integer counts")
    matrix = matrix.astype(np.int32)
    matrix.eliminate_zeros()
    if np.any(np.diff(matrix.indptr) == 0):
        raise ValueError("Selected a cell with no counts")
    result = ad.AnnData(X=matrix, obs=obs, var=var_out)
    output = STAGE / f"tabula_{slug}.h5ad"
    temporary = output.with_suffix(".partial.h5ad")
    result.write_h5ad(temporary, compression="gzip", compression_opts=1)
    temporary.replace(output)
    print(
        f"{slug}: {result.n_obs:,} cells, {result.n_vars:,} genes, "
        f"{obs.donor.nunique()} donors, {obs.cell_type.nunique()} types",
        flush=True,
    )
    return dict(
        **spec,
        url=url,
        input_file=path.name,
        collection_url=f"https://cellxgene.cziscience.com/collections/{spec['collection']}",
        output_file=str(output.relative_to(ROOT)),
        output_sha256=checksum(output),
        observation_counts=counts,
        n_genes=result.n_vars,
        n_donors=obs.donor.nunique(),
        n_cell_types=obs.cell_type.nunique(),
        batch_source=run_key,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    SOURCE.mkdir(exist_ok=True, parents=True)
    STAGE.mkdir(exist_ok=True, parents=True)
    samples = {slug: stage(slug, args.offline) for slug in STUDIES}
    info = dict(
        source="CZ CELLxGENE Discover lung H5ADs, schema 7.1.0, versions revised 2026-06-11",
        license="CC BY 4.0",
        terms="https://cellxgene.cziscience.com/tos",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        package_versions={k: version(k) for k in ("anndata", "h5py", "numpy", "pandas", "scipy")},
        accessed="2026-12-24",
        seed=SEED,
        cap_per_donor_type=CAP,
        selection="Within species, sorted donor and CL groups. Seeded NumPy PCG64 "
        "sampling without replacement, all cells for groups up to cap, source order retained.",
        filters="UBERON:0002048, 10x 3-prime, individual donor codes without slash, "
        "specific CL identifiers. For Microcebus omit possible contamination "
        "and mix/hybrid flags.",
        data="CSR int32 counts from raw.X for gene biotypes. Native feature IDs, "
        "CELLxGENE feature_name symbols and source observation index.",
        caveats=[
            "Tissue subsets duplicate cells in all-organ releases. Do not concatenate them.",
            "Species, protocol version, health, age, processing and annotation are confounded.",
            "Run ID is the human batch. Animal batch uses the donor code as a proxy.",
            "Human 10X records carry the source annotation ambient_removal=decontx. "
            "The staging script reads raw.X as supplied and applies no count corrections.",
            "CL labels are candidate matches. Native gene IDs require separate orthology review.",
            "Study donor codes are local. Do not attempt reidentification.",
        ],
        samples=samples,
    )
    (SOURCE / "provenance.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    main()
