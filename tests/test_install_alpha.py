"""Exercise the private release installer with synthetic files only."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from tools.install_alpha import install


class InstallAlphaTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.archive = root / "alpha.zip"
        self.target = root / "datasets/combined"
        self.manifest = root / "alpha-003.json"
        self.files = {"cellanalogy_alpha.h5ad": b"mock matrix", "episodes.jsonl": b"{}\n"}
        hashes = {name: sha256(data).hexdigest() for name, data in self.files.items()}
        hashes["model_inputs/inputs.jsonl.gz"] = sha256(b"omitted").hexdigest()
        card = {"version": "alpha-003", "files": hashes}
        self.manifest.write_text(json.dumps(card))
        self.files["manifest.json"] = self.manifest.read_bytes()

    def bundle(self, files):
        with ZipFile(self.archive, "w") as archive:
            for name, data in files.items():
                archive.writestr("datasets/combined/" + name, data)

    def test_install_creates_only_the_expected_files(self):
        self.bundle(self.files)
        install(self.archive, self.target, self.manifest)
        self.assertEqual({p.name: p.read_bytes() for p in self.target.iterdir()}, self.files)

    def test_reject_invalid_bundle_without_publishing(self):
        wrong = json.loads(self.manifest.read_text())
        wrong["files"]["episodes.jsonl"] = sha256(b"substitute").hexdigest()
        cases = {
            "missing": {k: v for k, v in self.files.items() if k != "episodes.jsonl"},
            "extra": {**self.files, "confirmation/hidden": b"extra"},
            "matrix": {**self.files, "cellanalogy_alpha.h5ad": b"corrupt"},
            "episodes": {**self.files, "episodes.jsonl": b"corrupt"},
            "manifest": {**self.files, "manifest.json": b'{"version":"alpha-002","files":{}}'},
            "substituted release": {
                **self.files,
                "episodes.jsonl": b"substitute",
                "manifest.json": json.dumps(wrong).encode(),
            },
        }
        for case, files in cases.items():
            with self.subTest(case=case):
                self.bundle(files)
                with self.assertRaises(ValueError):
                    install(self.archive, self.target, self.manifest)
                self.assertFalse(self.target.exists())

    def test_preserve_existing_target(self):
        self.bundle(self.files)
        self.target.mkdir(parents=True)
        original = self.target / "episodes.jsonl"
        original.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            install(self.archive, self.target, self.manifest)
        self.assertEqual(original.read_bytes(), b"existing")
