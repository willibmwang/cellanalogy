"""Build a versioned local alpha from staged, measured count matrices."""

import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import tempfile

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse

from . import ROOT
from .storage import current_dir, publish, version_of
from .episodes import SEED, split, make_tasks
from .verify import verify
from .export import package, Reader
from .coverage import describe

OBS = ["species", "tissue", "donor", "batch", "cell_type", "assay"]
LABELS = json.loads((Path(__file__).parents[1] / "cross_species/ontology.json").read_text())


def checksum(path):
    digest = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def counts(x):
    x = sparse.csr_matrix(x)
    x.eliminate_zeros()
    if (
        not np.isfinite(x.data).all()
        or (x.data < 0).any()
        or not np.equal(x.data, np.floor(x.data)).all()
        or np.any(np.diff(x.indptr) == 0)
        or x.data.max() > np.iinfo("int32").max
    ):
        raise ValueError("Expected nonempty cells with nonnegative integer counts")
    return x.astype("int32")


def read_source(path):
    name = path.stem
    data = ad.read_h5ad(path)
    obs = data.obs[OBS].copy()
    if not obs.index.is_unique or not data.var_names.is_unique or obs.isna().any().any():
        raise ValueError(f"Missing metadata or duplicate IDs in {name}")
    for col in OBS:
        obs[col] = obs[col].astype(str)
        if (
            obs[col]
            .str.strip()
            .str.lower()
            .isin(("", "unknown", "nan", "na", "pooled", "unassigned"))
            .any()
        ):
            raise ValueError(f"Unresolved {col} in {name}")
    if obs.donor.str.contains("/", regex=False).any() or any(
        obs[k].nunique() != 1 for k in ("species", "tissue", "assay")
    ):
        raise ValueError(f"Check donors, tissue or assay in {name}")
    obs.index = name + "/" + obs.index.astype(str)
    obs.index.name = None
    obs["source"] = name
    extra = [m for m in ("protein", "atac") if m in data.obsm]
    if len(extra) > 1:
        raise ValueError("Stage each modality pair separately")
    obs["unit"] = obs.batch if extra else obs.donor
    data.obs = obs
    data.X = counts(data.X)
    if extra:
        mod = extra[0]
        data.obsm[mod] = counts(data.obsm[mod])
        names = data.uns[mod + "_features"]
        if len(names) != data.obsm[mod].shape[1] or len(set(names)) != len(names):
            raise ValueError(f"Ambiguous {mod} features")
    return data, extra[0] if extra else None


def plan(sources, pools, limit):
    families = defaultdict(list)
    for name, (data, modality) in sources.items():
        if modality:
            yield from make_tasks(pools, [name], modality, limit)
        else:
            families[name.split("_")[0], data.obs.tissue.iloc[0]].append(name)
    for family in families.values():
        for a, b in combinations(family, 2):
            if sources[a][0].obs.species.iloc[0] != sources[b][0].obs.species.iloc[0]:
                yield from make_tasks(pools, [a, b], None, limit)

    # Reuse the existing animal profiles and their reference partition exactly once.
    # Only this reviewed pair of lung studies shares the CL label and kit criteria here.
    human = "travaglini_human"
    for animal in ("tabula_mouse", "tabula_lemur"):
        if animal not in sources or human not in sources:
            continue
        for name in (animal, human):
            dataset, paired = sources[name]
            if (
                paired
                or not dataset.obs.tissue.eq("lung").all()
                or not dataset.obs.assay.eq("10x 3' v2").all()
                or not dataset.obs.cell_type.str.fullmatch("CL:[0-9]{7}").all()
            ):
                raise ValueError(f"Invalid lung tissue, chemistry or labels for {name}")
        yield from make_tasks(pools, [human, animal], None, limit)


def combine(sources, obs, pools, tasks):
    # Retain only donor/type groups used by accepted templates.
    used = {idx for task in tasks for role in "ABCD" for idx in task[role]}
    keep, reserved = set(), set()
    for context, reference in pools.values():
        if used.intersection(context) or used.intersection(reference):
            keep.update(context + reference)
            reserved.update(reference)
    remap = {idx: i for i, idx in enumerate(sorted(keep))}
    for task in tasks:
        for role in "ABCD":
            task[role] = [remap[j] for j in task[role]]
    obs = obs.iloc[sorted(keep)].copy()
    obs["partition"] = ["reference" if i in reserved else "context" for i in sorted(keep)]
    obs["label"] = [LABELS.get(k, k) for k in obs.cell_type]
    features, matrices, extra = [], [], {}
    for name, (data, mod) in sources.items():
        idx = obs.index[obs.source == name]
        if not len(idx):
            raise ValueError(f"No eligible templates for {name}. Check the selected sources.")
        rows = data.obs_names.get_indexer(idx)
        var = pd.DataFrame(index=name + "/" + data.var_names.astype(str))
        var.index.name = None
        var["source"], var["feature_id"] = name, data.var_names.to_numpy()
        var["symbol"] = data.var["symbol"].astype(str).to_numpy()
        var["ortholog"] = data.var["ortholog"].astype(str).to_numpy() if "ortholog" in data.var else ""
        features.append(var)
        matrices.append(data.X[rows])
        if mod:
            if mod in extra:
                raise ValueError(f"Multiple panels need explicit {mod} feature alignment")
            extra[mod] = name, data.obsm[mod][rows], data.uns[mod + "_features"]
    result = ad.AnnData(X=sparse.block_diag(matrices, format="csr"), obs=obs, var=pd.concat(features))
    for mod, (name, matrix, columns) in extra.items():
        mask = (obs.source == name).to_numpy()
        result.obs["has_" + mod] = mask
        offset = int(np.flatnonzero(mask)[0])
        before = sparse.csr_matrix((offset, len(columns)), dtype="int32")
        after = sparse.csr_matrix((len(obs) - offset - matrix.shape[0], len(columns)), dtype="int32")
        result.obsm[mod] = sparse.vstack([before, matrix, after], format="csr")
        result.uns[mod + "_features"] = np.asarray(columns, dtype=str)
    return result


def build(root, version, names, limit=512):
    if not re.fullmatch(r"alpha-[0-9]{3,}", version):
        raise ValueError("Use a version such as alpha-001")
    if (
        not names
        or len(set(names)) != len(names)
        or any(not re.fullmatch(r"[a-z0-9_]+", n) for n in names)
    ):
        raise ValueError("Pass unique staged source stems")
    if limit <= 0:
        raise ValueError("Expected a positive template cap")
    root.mkdir(parents=True, exist_ok=True)
    current = current_dir(root)
    if (root / "releases" / version).exists() or (current.exists() and version_of(current) == version):
        raise FileExistsError("Use a new dataset version for the updated combined files")
    paths = {name: root / "staging" / (name + ".h5ad") for name in sorted(names)}
    sources = {n: read_source(p) for n, p in paths.items()}
    obs = pd.concat([a.obs for a, _ in sources.values()])
    if (current / "confirmation").exists():
        from .confirmation import guard_development
        guard_development(current, obs)
    pools = split(obs)
    tasks = list(plan(sources, pools, limit))
    if not tasks:
        raise ValueError("No valid templates")
    for i, task in enumerate(tasks):
        task["id"] = f"{version}-{i+1:07}"
    data = combine(sources, obs, pools, tasks)
    data.uns["release"] = version
    summary = verify(data, tasks)
    studies = {}
    for n, (source, mod) in sources.items():
        part = data.obs[data.obs.source == n]
        studies[n] = dict(
            staged_sha256=checksum(paths[n]),
            staged_cells=source.n_obs,
            cells=len(part),
            donors=part.donor.nunique(),
            types=part.cell_type.nunique(),
            species=part.species.iloc[0],
            tissue=part.tissue.iloc[0],
            assay=part.assay.iloc[0],
            rna_features=source.n_vars,
            extra_features={mod: source.obsm[mod].shape[1]} if mod else {},
        )
    with tempfile.TemporaryDirectory(dir=root, prefix=".building-") as tmp:
        work = Path(tmp) / version
        work.mkdir()
        atlas, index = work / "omnigenobench_alpha.h5ad", work / "episodes.jsonl"
        data.write_h5ad(atlas, compression="gzip", compression_opts=1)
        with index.open("w") as f:
            for t in tasks:
                print(json.dumps(t, separators=(",", ":")), file=f)
        # Verify the on-disk index against the round-tripped row order.
        saved = ad.read_h5ad(atlas, backed="r")
        try:
            with index.open() as f:
                if verify(saved, map(json.loads, f)) != summary:
                    raise ValueError("Round-trip verification failed")
        finally:
            saved.file.close()
        if package(work) != len(tasks):
            raise ValueError("Incomplete model stream")
        stream = work / "model_inputs" / "inputs.jsonl.gz"
        card = dict(
            version=version,
            status="development",
            seed=SEED,
            model_features=64,
            max_templates_per_pair=limit,
            sources=studies,
            cells=data.n_obs,
            reserved_cells=int((data.obs.partition == "reference").sum()),
            files={str(p.relative_to(work)): checksum(p) for p in (atlas, index, stream)},
            **summary,
        )
        (work / "manifest.json").write_text(json.dumps(card, indent=2) + "\n")
        describe(Reader(work), work / "metadata")
        publish(work, current)
    return card


def extend(root, version, additions, limit=None):
    """Keep existing inputs pinned when adding new domains to the current release."""
    previous = json.loads((root / "combined" / "manifest.json").read_text())
    names = list(previous["sources"])
    for n, info in previous["sources"].items():
        if checksum(root / "staging" / (n + ".h5ad")) != info["staged_sha256"]:
            raise ValueError(f"{n} changed. Audit the replacement and rebuild explicitly.")
    return build(
        root,
        version,
        names + list(additions),
        previous["max_templates_per_pair"] if limit is None else limit,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--version", required=True)
    parser.add_argument("--limit", type=int, help="Template cap per unordered pair (default 512)")
    parser.add_argument(
        "--extend", action="store_true", help="Keep all current inputs and add these sources"
    )
    parser.add_argument("sources", nargs="+", help="Staged names without .h5ad")
    args = parser.parse_args()
    if args.extend:
        card = extend(args.root, args.version, args.sources, args.limit)
    else:
        card = build(
            args.root, args.version, args.sources, args.limit if args.limit is not None else 512
        )
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
