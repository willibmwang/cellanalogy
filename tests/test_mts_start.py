"""Keep the prompts usable when the MTS playbooks change."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from tools import mts_start


class StarterTests(TestCase):
    def test_each_prompt_stands_alone_without_starting_the_suite(self):
        for role, prefix in (("anshul", "A"), ("minjun", "M")):
            for number in range(1, 5):
                task = f"{prefix}{number}"
                output = StringIO()
                with self.subTest(task=task), redirect_stdout(output), patch.object(
                    mts_start, "inventory", side_effect=AssertionError("Unrequested checks")
                ), patch("sys.argv", ["mts_start", role, "--prompt", task]):
                    mts_start.main()
                    prompt = output.getvalue()
                    self.assertIn("CONTRIBUTING.md", prompt)
                    self.assertIn(f"docs/mts-{role}.md section {task}", prompt)
                    self.assertNotIn("```", prompt)
                    self.assertTrue(prompt.split("\n\n", 1)[1].strip())

    def test_rejects_wrong_role_unknown_task_and_ambiguous_mode(self):
        for flags in (["--prompt", "M1"], ["--prompt", "A5"], ["--prompt", "A1", "--full"]):
            with self.subTest(flags=flags), redirect_stderr(StringIO()), patch(
                "sys.argv", ["mts_start", "anshul", *flags]
            ), self.assertRaises(SystemExit) as error:
                mts_start.main()
            self.assertEqual(error.exception.code, 2)
