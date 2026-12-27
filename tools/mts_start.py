"""Run the MTS onboarding checks from a checkout. No credentials or local release needed."""

import argparse
import csv
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASIC = {
    "anshul": ("modal_api", "modal_stream"),
    "minjun": (
        "alpha_episodes", "paired_core", "mts_minjun_cortex", "mts_minjun_index",
        "mts_minjun_inspect",
    ),
}
SHARED = ("paired_plan", "paired_score", "paired_report", "mmd", "mts_handoff")
EXTRA = {
    "anshul": ("modal_app", "modal_format", "modal_grade", "modal_run", "modal_validation",
               "rehearsal_v2"),
    "minjun": ("reconstruct_pairs", "donor_packet", "prostate_pairs", "mts_minjun_controls"),
}


def agent_prompt(role, task):
    """Read the marked prompt from the guide so the copied text stays current."""
    guide = f"docs/mts-{role}.md"
    text = (ROOT / guide).read_text(encoding="utf-8")
    marker = f"**Agent prompt for {task}**\n\n```text\n"
    if text.count(marker) != 1:
        raise ValueError(f"Expected one prompt for {task} in {guide}")
    body, end, _ = text.split(marker)[1].partition("\n```")
    if not end or not body.strip():
        raise ValueError(f"Incomplete prompt for {task} in {guide}")
    return (
        f"Work from the CellAnalogy repository root. Read CONTRIBUTING.md for MTS Next Steps "
        f"and {guide} section {task}. Do {task} only.\n"
        "Use synthetic fixtures and checked-in metadata. Leave private inputs, logs, "
        "credentials and confirmation data alone. Work offline. Preserve existing changes. "
        "Leave commits and submission to the reviewer.\n\n" + body
    )


def inventory(role):
    with (ROOT / "alpha/metadata/paired_core.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    total, = (row for row in rows if row["level"] == "all")
    print(f"Core: {total['pairs']} pairs, {total['input_slots']} slots, "
          f"{total['distinct_inputs']} distinct requests.")
    if role == "minjun":
        for row in rows:
            if (row["level"], row["family"], row["tissue"]) == (
                "direction", "animal-human", "middle temporal gyrus"
            ):
                print(f"{row['direction']}: {row['pairs']} pairs before matching, "
                      f"{row['receiver_donors']} receiver donors.")


def demo():
    """Show the existing scripted selector on synthetic anchors. No hidden evaluation."""
    from evaluation.rehearsal.practice import checkpoints, play

    support = dict(
        A=[[block, 1] for block, count in enumerate((11, 11, 10)) for _ in range(count)],
        B=[[block, 4] for block, count in enumerate((11, 11, 10)) for _ in range(count)],
        anchor_block_sizes=[11, 11, 10],
        output_shape=[8, 2],
    )
    runs = play(support, 11)
    if runs != play(support, 11):
        raise ValueError("Scripted A/B demo changed on replay")
    for mode, run in runs.items():
        print(f"Toy A/B replay ({mode}), selected rules after 1, 2 and 4 probes: {checkpoints(run)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=BASIC)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--full", action="store_true",
                      help="Include scientific tests using alpha/requirements.txt")
    mode.add_argument("--prompt", type=str.upper, metavar="TASK",
                      help="Print a single agent prompt (A1–A4 for Anshul, M1–M4 for Minjun)")
    args = parser.parse_args()
    if args.prompt is not None:
        try:
            print(agent_prompt(args.role, args.prompt))
        except ValueError as error:
            parser.error(str(error))
        return
    if args.full:
        try:
            import anndata  # noqa: F401
        except ImportError:
            parser.error("Install alpha/requirements.txt in this Python environment first.")
    inventory(args.role)
    names = ("install_alpha",) + BASIC[args.role]
    if args.full:
        names += SHARED + EXTRA[args.role]
    suite = unittest.TestSuite()
    for name in names:
        file = f"test_{name}.py"
        cases = unittest.TestLoader().discover(str(ROOT / "tests"), pattern=file)
        if not cases.countTestCases():
            parser.error(f"No tests found in {file}")
        suite.addTests(cases)
    result = unittest.TextTestRunner(stream=sys.stdout, buffer=True).run(suite)
    if not result.wasSuccessful() or result.skipped:
        parser.exit(1, "Resolve failures or skips before reporting these checks as passed.\n")
    if args.role == "anshul" and args.full:
        demo()
    print(f"Next: docs/mts-{args.role}.md, section {'A1' if args.role == 'anshul' else 'M1'}.")


if __name__ == "__main__":
    main()
