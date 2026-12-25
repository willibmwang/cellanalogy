"""Prepare, inspect and run the 17-model Modal preview. Only the run subcommand connects to Modal."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from alpha.build import checksum
from alpha.verify import require
from ..protocol import digest
from . import modal_api, modal_app, modal_format, modal_grade, modal_stream, paired_batch
from .batch_pilot import write


def prepare(folder, source, profile, environment, *, streaming=False):
    """Copy only the frozen worker packets from an already reviewed paired stage."""
    raw, _, original = paired_batch.verify(source)
    models = paired_batch._load(Path(__file__).with_name("modal_panel.json"))
    policy = modal_format.STREAM_POLICY if streaming else "provider_default"
    for job in models.values():
        bodies = [modal_format.request_body(job["repo"], json.loads(line), policy) for line in raw.splitlines()]
        job["body_sha256"] = digest(bodies)
    plan = dict(
        stage="modal-paired-preview-v1", release=original["release"],
        roster_sha256=original["roster_sha256"], packets_sha256=original["packets_sha256"],
        grader_sha256=original["grader_sha256"], controls_sha256=original["controls_sha256"],
        models=models, profile=profile, environment=environment, trials=1, max_tokens=None,
        requests=118, input_bound=22000, output_policy=policy,
        endpoint_prefix="ca-59-", api_sha256=checksum(Path(modal_api.__file__)),
    )
    if streaming:
        plan.update(endpoint_prefix="ca-counts-59-", concurrency=2,
                    stream_sha256=checksum(Path(modal_stream.__file__)),
                    first_data_seconds=900, idle_seconds=600, wall_seconds=3600)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    (folder / ".gitignore").write_text("*\n")
    (folder / "requests.jsonl").write_bytes(raw)
    write(folder / "plan.json", plan, new=True)
    write(folder / "approval.json", dict(
        plan_sha256=digest(plan), spending_approved=False, data_release_approved=False,
        approval_ref="",
    ), new=True)
    return plan


def status(folder):
    """Local progress only. Never print the packet, answer, or provider identifiers."""
    _, plan = modal_grade._stage(folder)
    for slug in plan["models"]:
        counts = Counter()
        for path in (folder / slug).glob("*.json"):
            record = paired_batch._load(path)
            counts[record["trace"].get("error", "ok")] += 1
        locked = (folder / f"{slug}.lock.json").is_file()
        if locked:
            modal_grade._locked(folder, slug, digest(plan))
        print(slug, f"{counts.total()}/{plan['requests']}", dict(counts),
              "locked" if locked else "unlocked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("prepare")
    create.add_argument("folder", type=Path)
    create.add_argument("--source", type=Path, required=True)
    create.add_argument("--profile", required=True)
    create.add_argument("--environment", required=True)
    create.add_argument("--stream-counts", action="store_true",
                        help="Prepare a separate streaming, schema-constrained trial")
    actions.add_parser("status").add_argument("folder", type=Path)
    run = actions.add_parser("run")
    run.add_argument("folder", type=Path)
    run.add_argument("slugs", nargs="+")
    mode = run.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="Run inference through the CellAnalogy App")
    mode.add_argument("--probe", action="store_true", help="Check model listings from the App only")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.folder, args.source, args.profile, args.environment, streaming=args.stream_counts)
        elif args.action == "status":
            status(args.folder)
        else:
            modal_app.launch(args.folder, args.slugs, live=args.live)
    except (ValueError, OSError, KeyError, ImportError, subprocess.SubprocessError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
