"""Offline checks with fake credentials. Never call the real Keychain or adapter."""

from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import patch


MAC = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/connect-mac.command"))
OPENAI = "sk-proj-" + "a" * 220
CLAUDE = "sk-ant-" + "b" * 210
GEMINI = "AQ." + "cZ-4_" * 38
STANDARD = "AIza" + "a1_-B" * 7


class MacKeysTests(unittest.TestCase):
    def test_batch_helper_only_reads_provider_jobs(self):
        key = SimpleNamespace(returncode=0, stdout=OPENAI.encode())
        with patch("sys.platform", "darwin"), patch("os.execve") as execute, \
                patch("subprocess.run", return_value=key) as keychain:
            for provider, action in [("google", "status"), ("openai", "submit")]:
                with self.assertRaises(SystemExit):
                    MAC["main"](["batch", provider, action, "sealed/test"])
            keychain.assert_not_called()
            MAC["main"](["batch", "openai", "collect", "sealed/test"])
            _, argv, child = execute.call_args.args
            self.assertIn("from evaluation.gateway.batch_pilot import main", argv[3])
            self.assertIn("collect", argv)
            self.assertEqual(argv[-3:], ["--provider", "openai", "--live"])
            self.assertNotIn(OPENAI, str(argv))
            self.assertEqual(child["OPENAI_API_KEY"], OPENAI)

    def test_paired_batch_uses_only_selected_credential_and_paired_entry_point(self):
        env = dict(OPENAI_API_KEY="other", ANTHROPIC_API_KEY="other", GEMINI_API_KEY="other",
                   GOOGLE_API_KEY="other")
        folder = "fake paired stage"
        for provider, name, key in (
            ("openai", "OPENAI_API_KEY", OPENAI),
            ("anthropic", "ANTHROPIC_API_KEY", CLAUDE),
        ):
            result = SimpleNamespace(returncode=0, stdout=key.encode())
            for action in ("submit", "status", "collect"):
                with self.subTest(provider=provider, action=action), patch("sys.platform", "darwin"), \
                        patch.dict(os.environ, env, clear=True), patch("os.execve") as execute, \
                        patch("subprocess.run", return_value=result) as security:
                    MAC["main"](["paired-batch", provider, action, folder])
                    self.assertEqual(security.call_args.args[0][5], "CellAnalogy." + provider)
                    execute.assert_called_once()
                    python, argv, child = execute.call_args.args
                    self.assertEqual(child, {name: key})
                    self.assertNotIn(key, str(argv))
                    self.assertEqual(argv[:3], [python, "-I", "-c"])
                    self.assertIn("from evaluation.gateway.paired_batch import main", argv[3])
                    self.assertEqual(argv[4:], [str(MAC["ROOT"]), action, str(Path(folder).resolve()),
                                                "--provider", provider, "--live"])

    def test_paired_batch_rejects_unsupported_commands_before_key_lookup(self):
        with patch("sys.platform", "darwin"), patch("os.execve") as execute, \
                patch("subprocess.run") as keychain:
            for args in (
                ["google", "submit", "test"],
                ["openai", "prepare", "test"],
                ["anthropic", "score", "test"],
                ["openai", "submit"],
                ["openai", "submit", "--live"],
                ["anthropic", "collect", "test", "--provider", "openai"],
            ):
                with self.subTest(args=args), self.assertRaises(SystemExit):
                    MAC["main"](["paired-batch", *args])
            keychain.assert_not_called()
            execute.assert_not_called()

    def test_hidden_setup_and_status(self):
        records = {}

        def keychain(argv, **kwargs):
            self.assertEqual(argv[0], "/usr/bin/security")
            self.assertNotIn(OPENAI, str(argv))
            self.assertNotIn(CLAUDE, str(argv))
            self.assertNotIn(GEMINI, str(argv))
            if argv[1] == "-i":
                command = kwargs["input"].decode().split()
                self.assertEqual(command[:4], ["add-generic-password", "-a", "CellAnalogy", "-s"])
                self.assertEqual(command[-3:-1], ["-U", "-X"])
                records[command[4]] = bytes.fromhex(command[-1])
                return SimpleNamespace(returncode=0)
            self.assertEqual(argv[1], "find-generic-password")
            if argv[-1] == "-w":
                return SimpleNamespace(returncode=0, stdout=records[argv[5]] + b"\n")
            return SimpleNamespace(returncode=0)

        output = StringIO()
        with patch("sys.platform", "darwin"), patch("sys.stdin.isatty", return_value=True), \
                patch("subprocess.run", side_effect=keychain), redirect_stdout(output), \
                patch("getpass.getpass", side_effect=[CLAUDE, OPENAI, CLAUDE, OPENAI, GEMINI]):
            MAC["main"]([])
            MAC["main"](["status"])
        self.assertEqual(records, {
            "CellAnalogy.openai": OPENAI.encode(),
            "CellAnalogy.anthropic": CLAUDE.encode(),
            "CellAnalogy.google": GEMINI.encode(),
        })
        self.assertEqual(output.getvalue().count("entry found"), 3)
        self.assertNotIn("sk-", output.getvalue())
        self.assertNotIn(GEMINI, output.getvalue())

    def test_google_understands_only_gemini_key_formats(self):
        matches = MAC["matches_provider"]
        for key in (GEMINI, STANDARD):
            self.assertTrue(matches("google", key))
            self.assertFalse(matches("openai", key))
            self.assertFalse(matches("anthropic", key))
        for key in (CLAUDE, OPENAI, "ya29." + "a" * 50, STANDARD[:-1], GEMINI[:20],
                    "AQx" + "a" * 140, GEMINI + "\n", GEMINI + " !", GEMINI + "a" * 1024):
            self.assertFalse(matches("google", key))

    def test_wrong_keychain_value_cannot_reach_google(self):
        result = SimpleNamespace(returncode=0, stdout=OPENAI.encode())
        with patch("subprocess.run", return_value=result), patch("os.execve") as execute:
            with self.assertRaises(SystemExit) as exc:
                MAC["launch"]("google", ["--live"])
            self.assertNotIn(OPENAI, str(exc.exception))
            execute.assert_not_called()

    def test_truncation_fails_readback(self):
        truncated = SimpleNamespace(returncode=0, stdout=OPENAI[:128].encode())
        with patch("subprocess.run", return_value=truncated):
            self.assertFalse(MAC["save_key"]("openai", OPENAI.encode()))

    def test_only_selected_key_reaches_trusted_adapter(self):
        env = dict(OPENAI_API_KEY="other", ANTHROPIC_API_KEY="other", GEMINI_API_KEY="other",
                   GOOGLE_API_KEY="other")
        for provider, name, key in (
            ("openai", "OPENAI_API_KEY", OPENAI),
            ("anthropic", "ANTHROPIC_API_KEY", CLAUDE),
            ("google", "GEMINI_API_KEY", GEMINI),
            ("google", "GEMINI_API_KEY", STANDARD),
        ):
            result = SimpleNamespace(returncode=0, stdout=key.encode() + b"\n")
            with self.subTest(provider=provider), patch.dict(os.environ, env, clear=True), \
                    patch("os.execve") as execute, patch("sys.platform", "darwin"), \
                    patch("subprocess.run", return_value=result) as security:
                MAC["main"](["adapter", provider, "--live", "--phase", "predict"])
                self.assertEqual(security.call_args.args[0][5], "CellAnalogy." + provider)
                _, argv, child = execute.call_args.args
                self.assertEqual(child, {name: key})
                self.assertNotIn(key, str(argv))
                self.assertTrue(argv[2].endswith("/evaluation/gateway/adapter.py"))
                self.assertEqual(argv[-2:], ["--provider", provider])
