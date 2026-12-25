"""Exercise the public export without access to private scorecards."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.export_leaderboard import MODELS, PAIRS, ROOT, STAGES, build, metrics


def fixture(pairs):
    return dict(pair_attempts=pairs, solved=pairs, pass_pct=100, valid_pairs=pairs,
                generations=2 * pairs, valid_generations=2 * pairs, outcomes={"ok": 2 * pairs},
                min_direction_validity_pct=100, eligible_for_rank=True, private="PRIVATE")


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        native = ("gpt-6.3-astra", "claude-opus-5-6")
        modal = tuple(name for name in MODELS if name not in native)[:17]
        for route, stage in STAGES.items():
            folder = self.root / stage
            folder.mkdir()
            models = native if route == "native" else modal
            request = b"PRIVATE"
            plan = dict(models=models, packets_sha256=sha256(request).hexdigest(),
                        roster_sha256="PRIVATE", grader_sha256="PRIVATE", max_output_tokens=4096,
                        max_tokens=None, output_policy="provider_default")
            report = dict(overall=fixture(59), arms={k: fixture(v) for k, v in PAIRS.items()})
            card = dict(schema="paired-pass-v1", primary_metric="pass_pct", trials=1,
                        pairs_per_trial=59, direction_validity_floor=.95, release="alpha-003",
                        models=dict.fromkeys(models, report))
            (folder / "requests.jsonl").write_bytes(request)
            (folder / "plan.json").write_text(json.dumps(plan))
            (folder / "scorecard.json").write_text(json.dumps(card))

    def test_allowlist_and_reproducible_order(self):
        result = build(self.root)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result, build(self.root))
        names = [row["name"] for row in result["models"]]
        self.assertEqual(len(set(names)), 19)
        self.assertEqual(names, sorted(names, key=str.casefold))
        self.assertEqual(set(result["models"][0]["overall"]),
                         {"pairs", "solved", "score", "valid", "outputs", "complete",
                          "eligible", "minimum"})

    def test_missing_arm_or_conflicting_totals_abort_export(self):
        path = self.root / STAGES["native"] / "scorecard.json"
        original = path.read_text()
        for missing in (True, False):
            card = json.loads(original)
            arms = next(iter(card["models"].values()))["arms"]
            if missing:
                arms.pop("animal-human")
            else:
                arms["animal-human"].update(solved=0, pass_pct=0)
            path.write_text(json.dumps(card))
            with self.assertRaises(ValueError):
                build(self.root)

    def test_missing_count_invalid_coverage_or_impossible_pair_count(self):
        row = fixture(24)
        del row["valid_pairs"]
        with self.assertRaises(KeyError):
            metrics(row, 24)
        for change in (dict(eligible_for_rank=False), dict(valid_pairs=23), dict(solved=25),
                       dict(min_direction_validity_pct=float("nan")), dict(generations=49)):
            with self.assertRaises(ValueError):
                metrics({**fixture(24), **change}, 24)

    def test_changed_inputs_stop_publication(self):
        (self.root / STAGES["modal"] / "requests.jsonl").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            build(self.root)

    def test_published_pilot(self):
        feed = json.loads((ROOT / "leaderboard/results.json").read_text())
        rows = feed["models"]
        self.assertEqual((len(rows), feed["trials"], feed["coverageFloor"]), (19, 1, 95))
        self.assertEqual([m["name"] for m in rows if m["overall"]["eligible"]], ["GPT-6.3 Astra"])
        self.assertEqual([m["overall"]["solved"] for m in rows[:4]], [33, 20, 13, 13])
        modal = [m["overall"] for m in rows if m["route"] == "modal"]
        self.assertEqual([sum(m[key] for m in modal) for key in ("pairs", "complete", "solved")],
                         [1003, 200, 56])
        for row in rows:
            self.assertEqual({arm: m["pairs"] for arm, m in row["arms"].items()}, PAIRS)
            for key in ("pairs", "solved", "valid", "complete", "outputs"):
                self.assertEqual(row["overall"][key], sum(m[key] for m in row["arms"].values()))
