"""Update generated files inside one persistent combined directory."""

import json
from pathlib import Path
import re
import tempfile


def version_of(path):
    version = json.loads((path / "manifest.json").read_text())["version"]
    if not re.fullmatch(r"alpha-[0-9]{3,}", version):
        raise ValueError("Invalid dataset version")
    return version


def current_dir(root):
    """Convert the old single symlink to a real directory, without copying matrices."""
    current = root / "combined"
    if current.is_symlink():
        target = current.resolve(strict=True)
        if target != root.resolve() / "releases" / version_of(target):
            raise ValueError("Unrecognized combined link")
        link = current.readlink()
        current.unlink()
        try:
            target.rename(current)
        except BaseException:
            current.symlink_to(link, target_is_directory=True)
            raise
    if current.exists() and not (current / "manifest.json").is_file():
        raise FileExistsError("Unrecognized combined directory")
    return current


def publish(work, current):
    """Install the checked build, rolling back moved files on failure. Commit the manifest last."""
    if not current.exists():
        work.rename(current)
        return
    # Leave unrelated organizer files in place. These paths belong to the builder.
    names = ["omnigenobench_alpha.h5ad", "episodes.jsonl", "model_inputs", "metadata", "manifest.json"]
    with tempfile.TemporaryDirectory(dir=current.parent, prefix=".previous-") as tmp:
        previous = Path(tmp)
        installed = []
        try:
            for name in names:
                destination = current / name
                if destination.exists():
                    destination.rename(previous / name)
                if (work / name).exists():
                    (work / name).rename(destination)
                    installed.append(name)
        except BaseException:
            for name in reversed(installed):
                (current / name).rename(work / name)
            for item in previous.iterdir():
                item.rename(current / item.name)
            raise
