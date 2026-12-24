"""Install the same-study spleen partition beneath the existing combined directory.

This command verifies counts and assignments only. No prediction, scoring or export for models.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import ROOT
from .build import build, checksum
from .check import check
from .export import Reader
from .verify import require
from .sources.spleen import stage, NAMES, individuals, read_obs

VERSION = "alpha-003"
DESTINATION = "confirmation"


def guard_development(current, obs):
    """Prevent later alpha builds from consuming any reserved Tabula donor."""
    folder = current / DESTINATION
    card = json.loads((folder / "manifest.json").read_text())
    path = folder / "omnigenobench_alpha.h5ad"
    require(checksum(path) == card["files"][path.name], "Changed confirmation matrix")
    held = read_obs(path)
    for slug, name in NAMES.items():
        reserved = individuals(slug, held.loc[held.source.eq(name), "donor"])
        tabula = obs.source.str.startswith("tabula_") & obs.species.str.lower().eq(slug)
        require(
            not individuals(slug, obs.loc[tabula, "donor"]) & reserved, "Reserved donor in development"
        )


def install(root):
    audit = stage(root, offline=True)
    current = root / "combined"
    locked = current / DESTINATION
    inputs = root / "staging/confirmation_spleen"
    parent = checksum(current / "manifest.json")
    require(
        audit["status"] == "locked" and audit["development_sha256"] == parent,
        "Staging must match the current release",
    )
    if locked.exists():
        card = verify_lock(root)
        require(card["screen_sha256"] == checksum(inputs / "manifest.json"), "Changed provenance")
        return card
    with TemporaryDirectory(dir=root, prefix=".seal-") as tmp:
        work = Path(tmp)
        (work / "staging").symlink_to(inputs.resolve(), target_is_directory=True)
        # Build and cross-check in isolation. Keep the development matrix and index immutable.
        card = build(work, VERSION, list(NAMES.values()))
        check(work)
        require(card["directions"] == audit["screen"]["directions"], "Audit and release differ")
        directory = work / "combined"
        matrix = directory / "omnigenobench_alpha.h5ad"
        index = directory / "episodes.jsonl"
        # A distinct ID namespace avoids collisions when auditing both partitions.
        rows = [json.loads(s) for s in index.read_text().splitlines()]
        for r in rows:
            r["id"] = "confirmation-" + r["id"]
        index.write_text("".join(json.dumps(t, separators=(",", ":")) + "\n" for t in rows))
        card.update(
            status="sealed",
            partition=DESTINATION,
            development_sha256=parent,
            screen_sha256=checksum(inputs / "manifest.json"),
            files={p.name: checksum(p) for p in (matrix, index)},
        )
        (directory / "manifest.json").write_text(json.dumps(card, indent=2) + "\n")
        output = work / "sealed"
        output.mkdir(mode=0o700)
        for filename in [*card["files"], "manifest.json"]:
            (directory / filename).rename(output / filename)
        require(checksum(current / "manifest.json") == parent, "Concurrent development change")
        output.rename(locked)
    return verify_lock(root)


def verify_lock(root):
    from .verify import verify

    current = root / "combined"
    path = current / DESTINATION
    card = json.loads((path / "manifest.json").read_text())
    require(card["status"] == "sealed" and card["partition"] == DESTINATION, "Wrong partition")
    require(card["development_sha256"] == checksum(current / "manifest.json"), "Development changed")
    require(set(card["files"]) == {"omnigenobench_alpha.h5ad", "episodes.jsonl"}, "Unexpected artifacts")
    for name, h in card["files"].items():
        require(checksum(path / name) == h, "Sealed partition changed")
    inputs = root / "staging/confirmation_spleen/manifest.json"
    require(checksum(inputs) == card["screen_sha256"], "Staging manifest changed")
    reader = Reader(path)
    tasks = list(reader.tasks())
    for i, t in enumerate(tasks):
        require(t["id"] == f"confirmation-{VERSION}-{i+1:07}", "Changed confirmation IDs")
        t["id"] = str(i)
    digest = sha256(json.dumps(tasks, sort_keys=True).encode()).hexdigest()
    require(digest == json.loads(inputs.read_text())["screen"]["assignment_sha256"], "Assignment drift")
    for k, v in verify(reader.data, tasks).items():
        require(card[k] == v, "Sealed summary changed")
    return card


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    result = install(parser.parse_args().root)
    print(json.dumps(result, indent=2))
