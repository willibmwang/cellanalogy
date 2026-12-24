"""Run from repository root with python -m evaluation."""

import argparse
from pathlib import Path

from alpha.episodes import SEED
from .worker import METHODS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="collect predictions without grading")
    run.add_argument("path", type=Path)
    run.add_argument(
        "--suite", help="pilot, balanced, human, full, paired, donor or dev-/test-FOLD", default="pilot"
    )
    run.add_argument("--visibility", choices=["named", "masked"], default="named")
    run.add_argument("--context", choices=["ab", "b"], default="ab")
    run.add_argument("--c-cells", type=int, choices=[1, 4, 8, 16], default=16)
    run.add_argument("--seed", type=int, default=SEED, help="built-in comparator seed")
    run.add_argument("--method", choices=["baselines", *METHODS], default="baselines")
    run.add_argument("--name", help="external system and version")
    run.add_argument(
        "--frozen", action="store_true", help="one stateless in-context request per episode"
    )
    run.add_argument("--timeout", type=int, default=60, help="seconds per external phase")
    run.add_argument("--adapter", nargs=argparse.REMAINDER, help="trusted adapter command, place last")
    score = sub.add_parser("score", help="check and score a sealed prediction log")
    score.add_argument("path", type=Path)
    targets = sub.add_parser("targets", help="test response to C after grading a suite")
    targets.add_argument("path", type=Path)
    for operation in (run, score, targets):
        operation.add_argument(
            "--confirmation", action="store_true", help="Use sealed spleen for final evaluation only"
        )
    args = vars(parser.parse_args())
    command = args.pop("command")
    if args.pop("confirmation"):
        from alpha import ROOT
        from alpha.confirmation import verify_lock

        if command == "run" and args["suite"] not in ("human", "full"):
            parser.error("Use the complete human or full suite on confirmation")
        verify_lock(ROOT)
        args["root"] = ROOT / "combined/confirmation"
    if command == "targets":
        from .targets import score_targets

        score_targets(**args)
    elif command == "run":
        from .runner import collect

        if args["adapter"] == [] or args["timeout"] <= 0:
            parser.error("The adapter needs a command and a positive timeout")
        collect(**args)
    else:
        from .scoring import score_run

        score_run(**args)


if __name__ == "__main__":
    main()
