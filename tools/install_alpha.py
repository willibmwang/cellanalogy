"""Install the organizer's alpha-003 ZIP outside the checkout, or verify an existing copy."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import BadZipFile, ZipFile

from alpha import ROOT

PIN = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
FILES = ("cellanalogy_alpha.h5ad", "episodes.jsonl", "manifest.json")
PREFIX = "datasets/combined/"


def verify(target, manifest):
    pinned = manifest.read_bytes()
    card = json.loads(pinned)
    if card["version"] != "alpha-003" or (target / "manifest.json").read_bytes() != pinned:
        raise ValueError("Expected the exact alpha-003 release manifest")
    for name in FILES[:2]:
        checksum = hashlib.sha256()
        with (target / name).open("rb") as stream:
            for block in iter(lambda: stream.read(4 << 20), b""):
                checksum.update(block)
        if checksum.hexdigest() != card["files"][name]:
            raise ValueError(f"Release checksum mismatch for {name}")


def install(archive, target, manifest):
    if target.exists() or target.is_symlink():
        raise FileExistsError("Refusing to replace an existing combined folder. Try --check.")
    with ZipFile(archive) as bundle:
        if sorted(bundle.namelist()) != sorted(PREFIX + name for name in FILES):
            raise ValueError("Expected exactly the three alpha-003 development files")
        if sum(item.file_size for item in bundle.infolist()) > 512 * 1024**2:
            raise ValueError("Unexpected size for alpha-003")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as stage:
            # Extract only the fixed filenames, then promote the complete verified folder.
            folder = Path(stage) / "combined"
            folder.mkdir(mode=0o700)
            for name in FILES:
                with bundle.open(PREFIX + name) as source, (folder / name).open("xb") as out:
                    shutil.copyfileobj(source, out)
            verify(folder, manifest)
            folder.rename(target)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("archive", nargs="?", type=Path, help="Downloaded organizer ZIP")
    mode.add_argument("--check", action="store_true", help="Verify without installing")
    args = cli.parse_args()
    target = ROOT / "combined"
    try:
        if args.check:
            verify(target, PIN)
        else:
            install(args.archive.expanduser(), target, PIN)
    except (OSError, ValueError, BadZipFile) as error:
        cli.error(str(error))
    print("Verified alpha-003 manifest, H5AD and episodes in ../datasets/combined/")


if __name__ == "__main__":
    main()
