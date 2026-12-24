"""Check public CELLxGENE metadata and Smart-seq2 lung coverage before staging."""

import json

import anndata as ad
import h5py
import pandas as pd
import requests

from alpha import ROOT
from alpha.build import checksum
from alpha.episodes import split, support, templates

COLLECTIONS = {
    "islets": "0a77d4c0-d5d0-40f0-aa1a-5e1429bcbd7e",
    "muscle": "2d40e6a7-f2fd-49ba-9db9-6b97e4c6dad5",
    "plate": "0b9d8a04-bb9d-44da-aa27-705bb65b54eb",
    "travaglini": "5d445965-6f1a-4b68-ba3a-b8f765155d3a",
}


def metadata(key):
    path = ROOT / "sources" / key / "collection.json"
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        response = requests.get(
            "https://api.cellxgene.cziscience.com/curation/v1/collections/" + COLLECTIONS[key],
            timeout=45,
        )
        response.raise_for_status()
        path.write_text(json.dumps(response.json(), indent=2))
    return json.loads(path.read_text())["datasets"]


def screen_pair(mouse, human):
    tables = []
    for name, path in (("mouse", mouse), ("human", human)):
        with h5py.File(path, "r") as file:
            frame = ad.io.read_elem(file["obs"])
        part = frame.loc[
            (frame.tissue_ontology_term_id == "UBERON:0002048")
            & (frame.assay == "Smart-seq2")
            & frame.cell_type_ontology_term_id.str.fullmatch("CL:[0-9]{7}")
            & (frame.cell_type_ontology_term_id != "CL:0000000")
            & ~frame.donor_id.str.contains("/|unknown|pooled", case=False)
        ].copy()
        tables.append(
            pd.DataFrame(
                {
                    "source": name,
                    "donor": part.donor_id.astype(str),
                    "unit": part.donor_id.astype(str),
                    "cell_type": part.cell_type_ontology_term_id.astype(str),
                },
                index=part.index,
            )
        )
    pools = split(pd.concat(tables))
    panels = [support(pools, name) for name in ("mouse", "human")]
    possible = list(templates(panels, 512))
    return dict(
        rows=[len(df) for df in tables],
        donors=[df.donor.nunique() for df in tables],
        templates=len(possible),
        targets=sorted({x for x, _, _ in possible}),
    )


PLATE = {
    "mouse": (
        "8f816fcf-982e-4448-b292-bd6b937701fd",
        "165d2010073e88f9992a04195ac66d4daa8c8f883b65e5ff10be8c60ee50ccd1",
    ),
    "human": (
        "c0ee0004-7bd1-4986-9b66-8a9d3593c0e6",
        "e99da4d25e3000ee1bbe04d379ac5dc35594ead69d58bcc846e87cfd3c5e6927",
    ),
}


def plate_sources():
    folder = ROOT / "sources" / "plate"
    folder.mkdir(exist_ok=True, parents=True)
    result = {}
    for name, (version, digest) in PLATE.items():
        target = folder / (name + ".h5ad")
        url = f"https://datasets.cellxgene.cziscience.com/{version}.h5ad"
        temp = target if target.exists() else target.with_suffix(".partial")
        if not target.exists():
            with requests.get(url, stream=True, timeout=(15, 120)) as response, temp.open(
                "wb"
            ) as stream:
                response.raise_for_status()
                for chunk in response.iter_content(2**20):
                    stream.write(chunk)
        if checksum(temp) != digest:
            raise ValueError(f"Unexpected Smart-seq2 source {name}")
        if target != temp:
            temp.replace(target)
        result[name] = dict(url=url, sha256=digest)
    return result


def main():
    for d in metadata("islets"):
        print(d["title"], d["donor_id"])
    for d in metadata("muscle"):
        if d["title"].endswith("muscle cells and nuclei"):
            print(d["title"], [x["label"] for x in d["tissue"]])
    result = {"sources": plate_sources(), "comparisons": {}}
    for name, f in (("Sapiens", "tabula/Sapiens.h5ad"), ("Travaglini", "plate/human.h5ad")):
        result["comparisons"][name] = screen_pair(
            ROOT / "sources/plate/mouse.h5ad", ROOT / "sources" / f
        )
        print("Smart-seq2 mouse and", name, result["comparisons"][name])
    (ROOT / "sources/plate/provenance.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
