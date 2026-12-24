"""Stage an organizer-only spleen holdout without publishing or scoring it."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import anndata as ad
import h5py
import numpy as np
import pandas as pd

from alpha import ROOT
from alpha.build import OBS, checksum, combine, counts, plan, read_source
from alpha.episodes import SEED, split, support, templates
from alpha.sources.screen import PLATE
from alpha.sources.tabula import CAP, STUDIES, retrieve
from alpha.verify import require, verify

ALPHA = Path(__file__).parents[1] / "releases" / "alpha-003.json"
SAMPLES = {
    "human": dict(
        **{k: STUDIES["human"][k] for k in ("name", "species", "assay", "doi", "collection")},
        chemistry="EFO:0009922",
        version="5498457f-6a18-4766-b9a3-a2c8c4662703",
        size=2654711797,
        sha256="abd9f7dee260e9f87cc3924dd8dd530f60c84cf8cd69caec010f16a99b1f0e1d",
    ),
    "mouse": dict(
        **{k: STUDIES["mouse"][k] for k in ("name", "species", "assay", "doi", "collection")},
        chemistry="EFO:0009899",
        version="45c07569-0bba-4fc3-ad5d-adf3ebae4fe4",
        size=424796332,
        sha256="7fb09d860047663978934f08c45f0e43658ef21ca50ad03d1dbb6f70606e6066",
    ),
}
NAMES = {slug: "tabula_spleen_" + slug for slug in SAMPLES}


def read_obs(path):
    with h5py.File(path, "r") as file:
        return ad.io.read_elem(file["obs"])


def individuals(slug, values):
    """Normalize study-local aliases and include every member of any excluded pool."""
    result = set()
    for value in set(values):
        code = str(value).strip().upper()
        if slug == "human":
            require(re.fullmatch(r"TSP[1-9]\d*", code), "Unrecognized human donor")
            result.add(code)
        else:
            # Mouse 10x uses age-sex-ID, the plate study uses age_ID_sex.
            plate = re.fullmatch(r"(\d+)_(\d+)_([FM])", code)
            if plate:
                code = plate.expand(r"\1-\3-\2")
            match = re.fullmatch(r"(\d+)-([FM])-(\d+(?:/\d+)*)", code)
            require(match, "Unrecognized mouse donor")
            age, sex, ids = match.groups()
            result.update(f"{int(age)}-{sex}-{int(i)}" for i in ids.split("/"))
    return result


def development(root):
    """Inspect all included rows across roles, directions, batches and assays."""
    release = json.loads(ALPHA.read_text())
    combined = root / "combined"
    require(json.loads((combined / "manifest.json").read_text()) == release, "Re-audit changed alpha")
    path = combined / "omnigenobench_alpha.h5ad"
    require(checksum(path) == release["files"][path.name], "Development matrix changed")
    obs = read_obs(path)
    return {
        slug: individuals(slug, obs.loc[obs.source.eq("tabula_" + slug), "donor"]) for slug in SAMPLES
    }


def lung_exclusions(root, offline):
    """Sensitivity analysis only. These original files also contain non-alpha donors."""
    excluded = {}
    for slug in SAMPLES:
        path, _ = retrieve(STUDIES[slug], offline, directory=root / "sources/tabula")
        excluded[slug] = individuals(slug, read_obs(path).donor_id)
    plate = dict(name="mouse", version=PLATE["mouse"][0], size=108076230, sha256=PLATE["mouse"][1])
    path, _ = retrieve(plate, offline, directory=root / "sources/plate")
    return excluded, individuals("mouse", read_obs(path).donor_id)


def candidates(obs, slug):
    spec = SAMPLES[slug]
    require(obs.index.is_unique, "Duplicate cell IDs")
    mask = (
        obs.tissue_ontology_term_id.eq("UBERON:0002106")
        & obs.assay.eq(spec["assay"])
        & obs.assay_ontology_term_id.eq(spec["chemistry"])
        & obs.tissue_type.eq("tissue")
        & obs.suspension_type.eq("cell")
        & obs.disease.eq("normal")
    )
    selected = {"source_cells": len(obs), "spleen_10x_normal": int(mask.sum())}
    donor = obs.donor_id.astype("string").fillna("")
    label = obs.cell_type_ontology_term_id.astype("string").fillna("")
    mask &= donor.str.fullmatch(r"TSP[1-9]\d*" if slug == "human" else r"[1-9]\d*-[FM]-[1-9]\d*")
    mask &= label.str.fullmatch(r"CL:[0-9]{7}") & label.ne("CL:0000000")
    frame = obs.loc[mask]
    batch = frame["10X_run" if slug == "human" else "donor_id"]
    require(not batch.isna().any(), "Unknown batch")
    table = pd.DataFrame(
        dict(
            source=NAMES[slug],
            species=spec["species"],
            tissue="spleen",
            donor=donor[mask].astype(str),
            unit=donor[mask].astype(str),
            batch=batch.astype(str),
            cell_type=label[mask].astype(str),
            assay=spec["assay"],
        ),
        index=frame.index,
    )
    require(table.groupby("batch").donor.nunique().le(1).all(), "Batch spans donors")
    selected.update(unpooled_specific_cl=len(table), donors=table.donor.nunique())
    return table, selected


def qualify(tables, excluded):
    """Use the production quotas and intersect all four labels within each donor."""
    kept = {s: df[~df.donor.isin(excluded[s])] for s, df in tables.items()}
    pools = split(pd.concat(kept.values()))
    eligible = list(templates([support(pools, name) for name in NAMES.values()], 512))
    report = dict(
        remaining_donors={s: df.donor.nunique() for s, df in kept.items()},
        remaining_cells={s: len(df) for s, df in kept.items()},
        templates_per_direction=len(eligible),
        targets=sorted({target for target, _, _ in eligible}),
    )
    groups = {s: set() for s in tables}
    for target, anchors, options in eligible:
        for slug, units in zip(NAMES, options):
            groups[slug].update((donor, k) for donor, _ in units for k in [target, *anchors])
    return groups, report


def measured(path, table, groups):
    rng = np.random.default_rng(SEED)
    index = table.groupby(["donor", "cell_type"]).indices
    rows = []
    for key in sorted(groups):
        group = index[key]
        rows.extend(group if len(group) <= CAP else rng.choice(group, CAP, replace=False))
    obs = table.iloc[sorted(rows)][OBS].copy()
    with h5py.File(path, "r") as f:
        positions = ad.io.read_elem(f["obs"]).index.get_indexer(obs.index)
        require((positions >= 0).all(), "Missing input cells")
        raw = f["raw"]
        features = ad.io.read_elem(raw["var"])
        genes = features.feature_biotype.eq("gene").to_numpy()
        symbols = features.loc[genes, "feature_name"]
        require(symbols.index.is_unique and not symbols.isna().any(), "Bad gene metadata")
        var = pd.DataFrame({"symbol": symbols.astype(str)})
        x = counts(ad.io.sparse_dataset(raw["X"])[positions, :][:, genes])
    return ad.AnnData(X=x, obs=obs, var=var)


def screen(folder, excluded):
    """Verify transient row assignments. Never write worker packets or compute outcomes."""
    sources = {name: read_source(folder / (name + ".h5ad")) for name in NAMES.values()}
    for slug, name in NAMES.items():
        frame = sources[name][0].obs
        require(not individuals(slug, frame.donor) & excluded[slug], "Development donor overlap")
        require(
            frame.tissue.eq("spleen").all()
            and frame.species.eq(SAMPLES[slug]["species"]).all()
            and frame.assay.eq(SAMPLES[slug]["assay"]).all(),
            "Wrong spleen source",
        )
    obs = pd.concat([a.obs for a, _ in sources.values()])
    pools = split(obs)
    tasks = list(plan(sources, pools, 512))
    for i, task in enumerate(tasks):
        task["id"] = str(i)
    data = combine(sources, obs, pools, tasks)
    report = verify(data, tasks)
    require(data.n_obs == len(obs), "Unused donor or type group")
    # Bind the lock to all role assignments, including repeats across templates.
    report["assignment_sha256"] = sha256(json.dumps(tasks, sort_keys=True).encode()).hexdigest()
    used = {r for t in tasks for role in "ABCD" for r in t[role]}
    for slug, name in NAMES.items():
        rows = {t["D"][0] for t in tasks if t["receiver"] == name}
        enough = sum(
            len(set(context) - used) >= 8
            for (source, *_), (context, hidden) in pools.items()
            if source == name and hidden and hidden[0] in rows
        )
        report[slug] = dict(
            cells=sources[name][0].n_obs,
            genes=sources[name][0].n_vars,
            receiver_groups=len(rows),
            groups_with_eight_spares=enough,
        )
    return report


def stage(root, offline):
    excluded = development(root)
    staging = root / "staging"
    destination = staging / "confirmation_spleen"
    if destination.exists():
        manifest = json.loads((destination / "manifest.json").read_text())
        require(
            manifest["status"] == "locked" and manifest["seed"] == SEED and manifest["cap"] == CAP,
            "Changed lock settings",
        )
        require(manifest["development_sha256"] == checksum(ALPHA), "Different development release")
        for slug, name in NAMES.items():
            require(
                all(manifest["samples"][slug][k] == v for k, v in SAMPLES[slug].items()),
                "Changed spleen input",
            )
            filename = name + ".h5ad"
            require(checksum(destination / filename) == manifest["files"][filename], "Changed lock")
        require(screen(destination, excluded) == manifest["screen"], "Eligibility changed")
        return manifest
    folder = root / "sources/tabula_spleen"
    for directory in (folder, root / "sources/plate", root / "sources/tabula", staging):
        directory.mkdir(parents=True, exist_ok=True)
    lung, plate = lung_exclusions(root, offline)
    paths, tables, inventory = {}, {}, {}
    for slug, spec in SAMPLES.items():
        paths[slug], url = retrieve(spec, offline, directory=folder)
        tables[slug], info = candidates(read_obs(paths[slug]), slug)
        inventory[slug] = dict(**spec, url=url, **info, development_donors=len(excluded[slug]))
    groups, main = qualify(tables, excluded)
    _, strict = qualify(tables, {s: lung[s] | excluded[s] for s in SAMPLES})
    _, all_lung = qualify(
        tables,
        {"mouse": lung["mouse"] | plate | excluded["mouse"], "human": lung["human"] | excluded["human"]},
    )
    provenance = dict(
        development="alpha-003",
        development_sha256=checksum(ALPHA),
        package_versions={k: version(k) for k in ("anndata", "h5py", "numpy", "pandas", "scipy")},
        terms="https://cellxgene.cziscience.com/tos",
        seed=SEED,
        cap=CAP,
        samples=inventory,
        after_development_exclusion=main,
        after_full_lung_files=strict,
        after_full_lung_and_mouse_plate=all_lung,
    )
    (folder / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    require(main["templates_per_direction"], "No eligible spleen templates")
    with TemporaryDirectory(dir=staging) as work:
        tmp = Path(work)
        files = {}
        for slug, name in NAMES.items():
            matrix = measured(paths[slug], tables[slug], groups[slug])
            path = tmp / f"{name}.h5ad"
            matrix.write_h5ad(path, compression="gzip", compression_opts=1)
            files[path.name] = checksum(path)
        report = screen(tmp, excluded)
        manifest = dict(**provenance, status="locked", files=files, screen=report)
        (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        tmp.rename(destination)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Forbid downloads")
    args = parser.parse_args()
    print(json.dumps(stage(ROOT, args.offline)["screen"], indent=2))
