import argparse
from pathlib import Path
from alpha.episodes import SEED
from .study import collect, score
from .environment import BUDGETS


def main():
    parser = argparse.ArgumentParser(description="Private development test of A/B rehearsal feedback")
    commands = parser.add_subparsers(dest="phase", required=True)
    run = commands.add_parser("collect")
    run.add_argument("path", type=Path)
    run.add_argument("--per-direction", type=int, default=8)
    run.add_argument("--seed", type=int, default=SEED)
    run.add_argument("--budget", type=int, choices=BUDGETS, default=8)
    run.add_argument("--no-feedback", dest="feedback", action="store_false")
    run.add_argument("--timeout", type=int, default=60)
    run.add_argument("--adapter", nargs=argparse.REMAINDER)
    grade = commands.add_parser("score")
    grade.add_argument("path", type=Path)
    args = vars(parser.parse_args())
    if args.pop("phase") == "collect":
        if args["adapter"] == []:
            parser.error("Expected a trusted adapter command")
        collect(**args)
    else:
        score(**args)


if __name__ == "__main__":
    main()
