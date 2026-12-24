"""Stage human lung cells for a same-chemistry comparison against two animal atlases."""

import json
from concurrent.futures import ThreadPoolExecutor
import time

import requests
import anndata as ad
import pandas as pd

from alpha import ROOT
from alpha.build import checksum, counts
from alpha.sources.tabula import select, SEED, CAP

FOLDER = ROOT / "sources" / "travaglini"
URL = "https://datasets.cellxgene.cziscience.com/f5568ea3-c249-4e4e-91f8-46abc30a5612.h5ad"
ETAG = "deee74eaae6917b04bbfa0cced389faf-72"
SIZE = 596270115
BLOCK = 8388608


def download():
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER / "lung_10x.h5ad"
    if not path.exists():
        parts = FOLDER / "parts"
        parts.mkdir(exist_ok=True)

        def get(i):
            part = parts / str(i)
            start = i * BLOCK
            stop = min(start + BLOCK, SIZE)
            if part.exists() and part.stat().st_size == stop - start:
                return part
            for attempt in range(5):
                try:
                    r = requests.get(
                        URL,
                        headers={"If-Match": f'"{ETAG}"', "Range": f"bytes={start}-{stop-1}"},
                        timeout=(10, 70),
                    )
                    r.raise_for_status()
                    if (
                        r.status_code != 206
                        or r.headers["Content-Range"] != f"bytes {start}-{stop-1}/{SIZE}"
                        or r.headers["ETag"].strip('"') != ETAG
                        or len(r.content) != stop - start
                    ):
                        raise ValueError("Unexpected asset version or range")
                    part.write_bytes(r.content)
                    return part
                except requests.RequestException:
                    if attempt == 4:
                        raise
                    time.sleep(2**attempt)

        with ThreadPoolExecutor(max_workers=4) as threads:
            pieces = list(threads.map(get, range((SIZE + BLOCK - 1) // BLOCK)))
        with path.with_suffix(".part").open("wb") as f:
            for p in pieces:
                f.write(p.read_bytes())
        path.with_suffix(".part").replace(path)
        for p in pieces:
            p.unlink()
        parts.rmdir()
    return path


def main():
    path = download()
    digest = checksum(path)
    if digest != "b93b256c2acb4fff13a74e21640b127f739dd75745909af8943dd5d40ae7d8c5":
        raise ValueError("Source hash mismatch")
    source = ad.read_h5ad(path)
    chosen, summary = select(source.obs, {"name": "Travaglini", "assay": "10x 3' v2"})
    meta = source.obs.iloc[chosen]
    if (
        summary["lung_10x_3prime"] != 60993
        or not meta.region.eq("normal").all()
        or not meta.is_primary_data.all()
        or not meta.suspension_type.eq("cell").all()
        or meta.donor_id.nunique() != 3
    ):
        raise ValueError("Unexpected lung cohort")
    obs = pd.DataFrame(
        {
            "donor": meta.donor_id.astype(str),
            "batch": meta.channel.astype(str),
            "species": "Human",
            "assay": meta.assay.astype(str),
            "tissue": "lung",
            "cell_type": meta.cell_type_ontology_term_id.astype(str),
        },
        index=meta.index,
    )
    genes = source.raw.var.feature_biotype.eq("gene").to_numpy()
    var = pd.DataFrame({"symbol": source.raw.var.loc[genes, "feature_name"].astype(str)})
    data = ad.AnnData(counts(source.raw.X[chosen][:, genes]), obs=obs, var=var)
    if not data.var_names.is_unique or not data.obs_names.is_unique:
        raise ValueError("Duplicate IDs")
    stage = ROOT / "staging" / "travaglini_human.h5ad"
    stage.parent.mkdir(exist_ok=True, parents=True)
    tmp = stage.with_suffix(".partial")
    data.write_h5ad(tmp, compression="gzip", compression_opts=1)
    saved = ad.read_h5ad(tmp)
    if not saved.obs_names.equals(meta.index) or (saved.X != source.raw.X[chosen][:, genes]).nnz:
        raise ValueError("Output counts or cell order changed")
    tmp.replace(stage)
    report = dict(
        study=source.uns["citation"],
        url=URL,
        sha256=digest,
        counts="raw.X gene counts",
        seed=SEED,
        cap_per_donor_type=CAP,
        donors=obs.donor.nunique(),
        cells=len(obs),
        filters=summary,
        selection="Select primary normal lung cells, 10x 3-prime v2, excluding blood. Sample within each donor and CL term as in Tabula.",
        caveats=[
            "Three donors. Several lung regions and enrichment compartments per donor.",
            "Same chemistry as Tabula mouse and mouse lemur. The studies and tissue preparation differ.",
        ],
        output=str(stage.relative_to(ROOT)),
        output_sha256=checksum(stage),
    )
    (FOLDER / "provenance.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()
