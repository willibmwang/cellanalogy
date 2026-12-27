"""Batch import on synthetic replies and a miniature synthetic development release."""

import csv
import gzip
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.gateway.batch_results import convert, write_run

try:
    import anndata as ad
    import numpy as np
    import pandas as pd
    from scipy import sparse
except ImportError:
    ad = None


def answer(n=7):
    return [[n] * 64 for _ in range(8)]


def openai(key, n=7, **changes):
    part = dict(type="output_text", text=json.dumps(answer(n)))
    reply = dict(
        model="model-2026-12-01",
        status="completed",
        usage=dict(input_tokens=13, output_tokens=12),
        output=[dict(type="reasoning"), dict(type="message", content=[part])],
    )
    reply.update(changes)
    return dict(custom_id=key, response=dict(status_code=200, body=reply), error=None)


def anthropic(key, **changes):
    reply = dict(
        model="model",
        stop_reason="end_turn",
        usage=dict(input_tokens=13, cache_read_input_tokens=7, output_tokens=5),
        content=[
            dict(type="thinking", thinking="private"),
            dict(type="text", text=json.dumps(answer())),
        ],
    )
    reply.update(changes)
    return dict(custom_id=key, result=dict(type="succeeded", message=reply))


# Reply decoding uses the frozen numerical validator. ID-only checks need no extras.
numeric_validation = unittest.skipUnless(
    find_spec("numpy") and find_spec("scipy"), "Install alpha/requirements.txt for numeric validation"
)


class BatchResultTests(unittest.TestCase):
    @numeric_validation
    def test_openai_output_and_errors_are_aligned_even_when_partial(self):
        lines = [
            openai("f", 9),
            openai("a"),
            dict(custom_id="b", error=dict(code="batch_expired", message="private")),
            openai("d", status="incomplete"),
            openai("e", 2**31),
            openai("g", False),
            openai("h", model="model-2026-99-01"),
            openai("i", model="model-alternate"),
        ]
        traces, rows = convert("openai", "model", list("abcdefghi"), iter(lines))
        self.assertEqual([r["custom_id"] for r in rows], list("abcdefghi"))
        self.assertEqual(
            [r["status"] for r in rows],
            [
                "ok",
                "batch_expired",
                "missing",
                "incomplete",
                "invalid",
                "ok",
                "invalid",
                "model_mismatch",
                "model_mismatch",
            ],
        )
        self.assertEqual(traces[0], {"prediction": answer()})
        self.assertEqual(traces[5], {"prediction": answer(9)})
        self.assertEqual(rows[0]["version"], "model-2026-12-01")
        self.assertIsNone(rows[2]["output_tokens"])
        self.assertEqual(rows[3]["output_tokens"], 12)
        self.assertEqual(traces[2], {"error": "missing"})
        self.assertNotIn("private", str((traces, rows)))

    @numeric_validation
    def test_anthropic_fallbacks_refusals_and_expiry(self):
        lines = [
            anthropic("a"),
            anthropic("b", model="substitution", content=[{"type": "fallback"}]),
            anthropic("c", stop_reason="max_tokens"),
            anthropic("d", stop_reason="refusal"),
            dict(custom_id="e", result=dict(type="expired")),
            anthropic("f", model="model-2026-12-01"),
            anthropic("g", content=[dict(type="text", text="private")]),
            dict(custom_id="h", result=dict(type="errored", error={"message": "private"})),
        ]
        lines[0]["result"]["message"]["usage"]["iterations"] = None
        extra = anthropic("i")
        extra["result"]["message"]["usage"]["iterations"] = [{"type": "fallback_message"}]
        traces, rows = convert("anthropic", "model", list("abcdefghi"), lines + [extra])
        self.assertEqual(
            [r["status"] for r in rows],
            [
                "ok",
                "fallback",
                "max_tokens",
                "refusal",
                "expired",
                "model_mismatch",
                "invalid",
                "errored",
                "fallback",
            ],
        )
        self.assertEqual(rows[0]["input_tokens"], 20)
        self.assertEqual(rows[1]["version"], "substitution")
        self.assertEqual(rows[6]["output_tokens"], 5)
        self.assertTrue(all("prediction" not in t for t in traces[1:]))
        self.assertNotIn("private", str((traces, rows)))

    def test_id_integrity(self):
        for ids, lines in [
            (["a", "a"], []),
            (["a"], [openai("a"), openai("a")]),
            (["a"], [openai("b")]),
            (["a"], [{}]),
        ]:
            with self.assertRaises(ValueError):
                convert("openai", "model", ids, lines)

    @unittest.skipIf(ad is None, "Install alpha/requirements.txt to check grader integration")
    def test_frozen_record_hashes_and_scoring(self):
        from alpha.build import build
        from alpha.export import Reader
        from evaluation.pilot_catalog import export
        from evaluation.protocol import Episode, assignments
        from evaluation.runner import attempt
        from evaluation.scoring import score_run

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "staging").mkdir()
            names = ["fixture_mouse", "fixture_human"]
            for name in names:
                labels = list("abcd") * 96
                obs = pd.DataFrame(
                    dict(
                        species=name,
                        tissue="tissue",
                        assay="demo",
                        cell_type=labels,
                        donor=np.repeat(["a", "b", "c"], 128),
                        batch="test",
                    ),
                    index=list(map(str, range(len(labels)))),
                )
                names_in_panel = [f"gene{i}" for i in range(64)]
                var = pd.DataFrame(dict(symbol=names_in_panel), index=names_in_panel)
                counts = sparse.csr_matrix(np.arange(len(labels) * 64).reshape(-1, 64) % 17 + 1)
                ad.AnnData(counts, obs=obs, var=var).write_h5ad(root / "staging" / f"{name}.h5ad")
            build(root, "alpha-001", names, limit=1)
            reader = Reader(root / "combined")
            n = export(reader, root / "preview")
            expected = sha256((root / "preview" / "requests.jsonl").read_bytes()).hexdigest()
            ids = [str(i) for i in range(n)]
            traces, _ = convert("openai", "model", ids, [openai(i) for i in ids[1:]])
            path = root / "run"
            with (
                patch("alpha.export.Reader", return_value=reader),
                patch.object(Episode, "reference", side_effect=AssertionError("read D")),
            ):
                for rows, fingerprint in [(traces, "wrong"), (traces[:-1], expected)]:
                    with self.assertRaises(ValueError):
                        write_run(path, "model", rows, "start", "end", fingerprint)
                    self.assertFalse(path.exists())
                manifest = write_run(path, "model", traces, "start", "end", expected)
                with self.assertRaises(FileExistsError):
                    write_run(path, "model", traces, "start", "end", expected)
            self.assertEqual(manifest["episodes"], n)
            self.assertEqual(manifest["requests_sha256"], expected)
            with gzip.open(path / "predictions.jsonl.gz", "rt") as stream:
                for case, line in zip(
                    assignments(reader.tasks(), reader, "pilot"), stream, strict=True
                ):
                    recorded = json.loads(line)["outputs"]["model"]
                    ep = Episode(reader, case)
                    with patch("evaluation.runner.call", return_value=answer()):
                        replay = attempt(ep, ep.support(), "model", 1, ["demo"], 1, True)
                    for key in ("fit_sha256", "query_sha256", "request_sha256"):
                        self.assertEqual(recorded[key], replay[key])
            score_run(path, root / "combined")
            with gzip.open(path / "scores.csv.gz", "rt") as f:
                self.assertEqual(
                    [r["status"] for r in csv.DictReader(f)], ["missing"] + ["ok"] * (n - 1)
                )
