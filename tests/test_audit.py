from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.audit_sources import BOUNDS, inside, load


class AuditTests(unittest.TestCase):
    def test_boundary_assignments(self):
        for gene, value, expected in [
            ("BRCA1", "-0.748", ["Functional"]),
            ("BRCA1", "-1.328", ["Non-functional"]),
            ("BRCA1", "-0.8", ["Intermediate"]),
            ("MSH2", "0", []),
            ("MSH2", "0.1", ["Loss of function"]),
            ("PTEN", "-2.13", ["Truncation-like", "Hypomorphic"]),
        ]:
            matching = [name for name, bounds in BOUNDS[gene].items()
                        if inside(Decimal(value), *bounds)]
            self.assertEqual(matching, expected)

    def test_corrupted_cache_rejected_offline(self):
        with TemporaryDirectory() as folder:
            cache = Path(folder)
            (cache / "civic.tsv").write_text("unexpected content")
            with self.assertRaisesRegex(ValueError, "pinned release"):
                load(cache, "civic.tsv", "unused")
