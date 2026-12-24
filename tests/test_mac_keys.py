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


class MacKeysTests(unittest.TestCase):
    def test_hidden_setup_and_status(self):
        records = {}

        def keychain(argv, **kwargs):
            self.assertEqual(argv[0], "/usr/bin/security")
            self.assertNotIn(OPENAI, str(argv))
            self.assertNotIn(CLAUDE, str(argv))
            if argv[1] == "-i":
                command = kwargs["input"].decode().split()
                self.assertEqual(command[0], "add-generic-password")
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
                patch("getpass.getpass", side_effect=[CLAUDE, OPENAI, CLAUDE]):
            MAC["main"]([])
            MAC["main"](["status"])
        self.assertEqual(records, {
            "OmniGenoBench.openai": OPENAI.encode(),
            "OmniGenoBench.anthropic": CLAUDE.encode(),
        })
        self.assertEqual(output.getvalue().count("entry found"), 2)
        self.assertNotIn("sk-", output.getvalue())

    def test_truncation_fails_readback(self):
        truncated = SimpleNamespace(returncode=0, stdout=OPENAI[:128].encode())
        with patch("subprocess.run", return_value=truncated):
            self.assertFalse(MAC["save_key"]("openai", OPENAI.encode()))

    def test_only_selected_key_reaches_trusted_adapter(self):
        env = dict(OPENAI_API_KEY="other", ANTHROPIC_API_KEY="other", GEMINI_API_KEY="other")
        result = SimpleNamespace(returncode=0, stdout=CLAUDE.encode() + b"\n")
        with patch.dict(os.environ, env, clear=True), patch("os.execve") as execute, \
                patch("subprocess.run", return_value=result):
            MAC["launch"]("anthropic", ["--live", "--phase", "predict"])
        _, argv, child = execute.call_args.args
        self.assertEqual(child, {"ANTHROPIC_API_KEY": CLAUDE})
        self.assertNotIn(CLAUDE, str(argv))
        self.assertTrue(argv[2].endswith("/evaluation/gateway/adapter.py"))
        self.assertEqual(argv[-2:], ["--provider", "anthropic"])
