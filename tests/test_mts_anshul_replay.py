"""A1 synthetic regression checks. The slow reference math lives only here."""

from copy import deepcopy
import hashlib
from itertools import combinations
import json
import math
import random
from statistics import median
import unittest
from unittest.mock import Mock

try:
    import anndata
except ImportError:
    anndata = None

if anndata is not None:
    from alpha.episodes import SEED
    from evaluation.paired_report import scorecard
    from evaluation.paired_score import _outcome, score
    from evaluation.protocol import digest
    from evaluation.worker import predict
    from test_paired_score import fixture, matrix
    from tools import mts_anshul_replay as audit


def transformed(rows):
    return [list(map(math.log1p, row)) for row in rows]


def scale(b):
    distances = [math.dist(x, y) for x, y in combinations(transformed(b), 2)]
    return median([d for d in distances if d > 0] or [1.0])


def distance(x, y, sigma):
    def mean_kernel(left, right):
        total = 0
        for a in left:
            for b in right:
                d2 = math.dist(a, b) ** 2
                total += sum(math.exp(-d2 / (2 * (s * sigma) ** 2))
                             for s in (0.5, 1, 2)) / 3
        return total / (len(left) * len(right))

    x, y = transformed(x), transformed(y)
    return mean_kernel(x, x) + mean_kernel(y, y) - 2 * mean_kernel(x, y)


def verdict(x, y, base):
    if x is None or y is None:
        return False
    gains = ((x[1] + y[0] - x[0] - y[1]) / 2, base[0] - x[0], base[1] - y[1])
    return all(g > 1e-12 for g in gains)


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt for A1 checks")
class ScoreAudit(unittest.TestCase):
    def setUp(self):
        self.reader, pairs, self.answers = fixture()
        self.pairs = pairs
        self.pair = pairs[0]
        self.x, self.y = self.pair.keys

    def grade(self):
        return score(self.reader, self.pairs, self.answers)

    def test_independent_math_and_shared_draw(self):
        support = self.pair.left.support()
        for varied in (False, True):
            if varied:
                support["B"] = [[i, i % 4] * 32 for i in range(32)]
            b = support["B"]
            sigma = scale(b)
            key = hashlib.sha256(json.dumps([SEED, b], separators=(",", ":")).encode())
            draw = random.Random(key.digest()).sample(b, 8)
            for ep in (self.pair.left, self.pair.right):
                self.assertEqual(predict({**support, **ep.query()}, "resample-b", SEED), draw)
            refs = [ep.reference() for ep in (self.pair.left, self.pair.right)]
            self.answers[self.x]["prediction"] = [[i % 3, i] * 32 for i in range(8)]
            x, y, base = [[distance(rows, d, sigma) for d in refs] for rows in
                          (self.answers[self.x]["prediction"], matrix(8, 2), draw)]
            for _ in range(2):
                result = self.grade()
                row = result["rows"][0]
                for i, losses in enumerate((x, y)):
                    t = row["targets"][i]
                    self.assertAlmostEqual(t["mmd2"], losses[i], places=12)
                    self.assertAlmostEqual(t["exchanged_mmd2"], losses[1-i], places=12)
                    self.assertAlmostEqual(t["resample_b_mmd2"], base[i], places=12)
                self.assertEqual(row["passed"], verdict(x, y, base))
                report = scorecard([{"toy": result}])["models"]["toy"]["overall"]
                self.assertAlmostEqual(report["pass_pct"], 100 * (2 + verdict(x, y, base)) / 3)
                self.answers[self.x]["prediction"].reverse()
            for k in self.pair.keys:
                self.answers[k] = {"prediction": draw}
            self.assertEqual(self.grade()["rows"][0]["assignment"], 0.5)
            self.answers[self.y] = {"prediction": matrix(8, 2)}

    def test_pass_swap_tie_and_one_sided(self):
        x, y = self.answers[self.x], self.answers[self.y]
        for first, second, match, passed in [
            (x, y, 1, 1), (y, x, 0, 0), (x, x, 0.5, 0),
            ({"prediction": matrix(8, 0)}, y, 1, 0),
        ]:
            self.answers[self.x], self.answers[self.y] = first, second
            row = self.grade()["rows"][0]
            self.assertEqual((row["assignment"], row["passed"]), (match, passed))
        for by in (0.15, 0.30):
            args = ((0.10, 0.60), (0.50, 0.20), (0.30, by))
            self.assertEqual(verdict(*args), by == 0.30)
            self.assertEqual(_outcome(*args)["passed"], verdict(*args))

    def test_strict_thresholds(self):
        eps = 1e-12
        for gain in (math.nextafter(eps, 0), eps, math.nextafter(eps, 1)):
            for a, b, c in ((gain, 1, 1), (1, gain, 1), (1, 1, gain)):
                args = ((0, a), (a, 0), (b, c))
                self.assertEqual(verdict(*args), gain > eps)
                self.assertEqual(_outcome(*args)["passed"], verdict(*args))

    def test_invalid_and_missing(self):
        errors = [None, {"error": "refusal"}, {"error": "truncated"}]
        bad = [matrix(7, 1), [[1]*65]*8] + [matrix(8, v) for v in (True, -1, 1.0, 2**31)]
        for trace in errors + [{"prediction": m} for m in bad]:
            self.answers.pop(self.x, None)
            if trace:
                self.answers[self.x] = trace
            result = self.grade()
            row = result["rows"][0]
            self.assertFalse(row["passed"])
            self.assertEqual([t["mmd2"] for t in row["targets"]], [None, 0])
            report = scorecard([{"toy": result}])["models"]["toy"]["overall"]
            self.assertEqual(report["pair_attempts"], 3)
            self.assertAlmostEqual(report["pass_pct"], 200/3)

    def test_locked_join(self):
        items = list(self.answers.items())
        expected = self.grade()
        self.answers = audit.join(self.pairs, reversed(items))
        self.assertEqual(self.grade(), expected)
        for extra in (("unknown", {}), (self.x, {"error": "refusal"})):
            with self.assertRaises(ValueError):
                audit.join(self.pairs, items + [extra])

    def test_direction_floor_and_three_trials(self):
        reader, pairs, answers = audit.examples(30)
        for i, eligible in enumerate((True, False)):
            del answers[pairs[i].keys[0]]
            result = score(reader, pairs, answers)
            overall = scorecard([{"toy": result}])["models"]["toy"]["overall"]
            self.assertGreater(overall["validity_pct"], 95)
            self.assertEqual(overall["min_direction_validity_pct"], 95 - 5*i)
            self.assertEqual(overall["eligible_for_rank"], eligible)
        ok = self.grade()
        self.answers.clear()
        miss = self.grade()
        trials = [{"a": r, "b": miss} for r in (ok, miss, miss)]
        overall = scorecard(trials)["models"]["a"]["overall"]
        self.assertAlmostEqual(overall["pass_pct"], 100/3)
        self.assertIsNone(overall["mean_mmd2_shared"])

    def test_published_arithmetic_only(self):
        neither, one, wrong, lost, passed = 577, 226, 31, 113, 56
        complete = wrong + lost + passed
        assigned = neither + one + complete
        self.assertEqual((assigned, complete, lost + passed), (17 * 59, 200, 169))
        self.assertEqual((one + 2 * complete, 2 * assigned), (626, 2006))

    def test_waterfall(self):
        rows = audit.five_cases()["rows"]
        counts, errors = audit.waterfall(rows)
        self.assertEqual(list(counts.values()), [1]*5)
        self.assertEqual(errors, {"missing": 2, "refusal": 1})
        report = scorecard([{"toy": {"rows": rows}}])["models"]["toy"]["overall"]
        self.assertEqual((report["valid_generations"], report["pass_pct"]), (7, 20))
        rows[0]["valid"] = True
        with self.assertRaises(ValueError):
            audit.waterfall(rows)


@unittest.skipIf(anndata is None, "Install alpha/requirements.txt for A1 checks")
class ReplayAudit(unittest.TestCase):
    def test_replay_and_isolation(self):
        trace = audit.record(11)
        self.assertEqual(audit.verify(trace), digest(trace))
        self.assertEqual(audit.checkpoints(trace["runs"]["distribution"]),
                         {1: "marginal/all", 2: "marginal/nearest", 4: "marginal/nearest"})
        for trial in trace["runs"]["blind"]["history"]:
            self.assertLessEqual(set(trial), {"probe", "incumbent"})
        self.assertEqual(audit.demo(11), audit.demo(11))

    def test_reject_mutations_before_query(self):
        original = audit.record(11)
        for field in ("mmd2", "probe", "committed", "trace_sha256", "observations", "support"):
            trace = deepcopy(original)
            run = trace["runs"]["distribution"]
            if field in ("mmd2", "probe"):
                run["history"][0][field] = 99 if field == "mmd2" else "poisson/all"
                run["trace_sha256"] = digest(run["history"])
            elif field == "support":
                trace[field] = "changed"
            elif field == "observations":
                run[field][1] = "changed"
            else:
                run[field] = "marginal/all"
            query, reference = Mock(), Mock()
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit.evaluate(trace, query, reference)
            query.assert_not_called()
            reference.assert_not_called()
