"""Collect predictions before the independent scoring pass. Run only trusted adapters."""

from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import tempfile
from time import monotonic

import numpy as np

from alpha.export import Reader
from alpha.build import checksum
from alpha.episodes import SEED
from . import worker
from .protocol import assignments, digest, encode, Episode

MAX_BYTES = 1 << 20


def stamp():
    return datetime.now(timezone.utc).isoformat()


def snapshot(reader):
    card = json.loads((reader.path / "manifest.json").read_text())
    if card["model_features"] != 64 or reader.data.uns["release"] != card["version"]:
        raise ValueError("Expected a verified 64-feature alpha")
    for fname in ("omnigenobench_alpha.h5ad", "episodes.jsonl"):
        if checksum(reader.path / fname) != card["files"][fname]:
            raise ValueError(f"Release mismatch for {fname}")
    return {"release": card["version"], "manifest_sha256": digest(card)}


def source_hashes():
    here = Path(__file__).resolve().parent
    return {p.name: checksum(p) for p in sorted(here.glob("*.py"))}


class AdapterError(Exception):
    pass


def call(adapter, phase, packet, timeout):
    """Host-controlled JSON exchange. A process boundary alone is not a sandbox."""
    with tempfile.TemporaryDirectory() as cwd:
        try:
            result = subprocess.run(
                [*adapter, "--phase", phase],
                cwd=cwd,
                input=encode(packet),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise AdapterError(phase + "_timeout") from e
    if result.returncode:
        raise AdapterError(phase + "_exit")
    if len(result.stdout) > MAX_BYTES:
        raise AdapterError(phase + "_oversized")
    try:
        obj = json.loads(result.stdout)
        encode(obj)  # reject nonfinite numbers
        return obj
    except (ValueError, RecursionError) as e:
        raise AdapterError(phase + "_json") from e


def attempt(episode, support, method, seed, adapter, timeout):
    start = monotonic()
    trace = {}
    try:
        state = call(adapter, "fit", support, timeout) if adapter else worker.fit(support, method, seed)
        if not isinstance(state, dict):
            raise AdapterError("fit_not_object")
        # A serialized commitment prevents mutable state from crossing the boundary.
        frozen = encode(state)
        trace["fit_sha256"] = sha256(frozen).hexdigest()
        trace["fit_ms"] = round((monotonic() - start) * 1000, 3)
        query = episode.query()
        trace["query_sha256"] = digest(query)
        state = json.loads(frozen)
        prediction = (
            call(adapter, "generate", dict(state=state, query=query), timeout)
            if adapter
            else worker.generate(state, query)
        )
        trace["prediction"] = prediction
    except AdapterError as e:
        trace["error"] = str(e)
    trace["elapsed_ms"] = round((monotonic() - start) * 1000, 3)
    return trace


def collect(
    path,
    suite="pilot",
    visibility="named",
    context="ab",
    c_cells=16,
    seed=SEED,
    method="baselines",
    name=None,
    adapter=None,
    timeout=60,
    root=None,
):
    if path.exists():
        raise FileExistsError("Choose a new run directory to preserve prior predictions")
    if adapter:
        if not name or name in worker.METHODS or method != "baselines":
            raise ValueError("Give the external adapter a unique --name and omit --method")
        models = [name]
    else:
        if name:
            raise ValueError("--name requires --adapter")
        models = (
            [m for m in worker.METHODS if context == "ab" or m != "poisson-abc"]
            if method == "baselines"
            else [method]
        )
        if context == "b" and "poisson-abc" in models:
            raise ValueError("poisson-abc needs A")
    reader = Reader(root) if root else Reader()
    config = dict(suite=suite, visibility=visibility, context=context, c_cells=c_cells, seed=seed)
    manifest = dict(
        **snapshot(reader),
        config=config,
        models=models,
        started=stamp(),
        code=source_hashes(),
        adapter_command_sha256=digest(adapter) if adapter else None,
        seconds_per_phase=timeout if adapter else None,
        python=platform.python_version(),
        numpy=np.__version__,
    )
    tasks = list(reader.tasks())
    path.mkdir(parents=True, mode=0o700)
    total = 0
    predictions = path / "predictions.jsonl.gz"
    with gzip.open(predictions, "xt", compresslevel=1) as stream:
        for case in assignments(tasks, reader, suite):
            ep = Episode(reader, case, visibility, context, c_cells)
            support = ep.support()
            record = dict(
                case=case.matched["id"],
                support_sha256=digest(support),
                outputs={m: attempt(ep, support, m, seed, adapter, timeout) for m in models},
            )
            stream.write(encode(record).decode() + "\n")
            total += 1
    if not total:
        raise ValueError("No eligible episodes")
    manifest.update(episodes=total, finished=stamp(), predictions_sha256=checksum(predictions))
    (path / "run.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Recorded {total:,} episodes for {len(models)} systems in {path}.")
