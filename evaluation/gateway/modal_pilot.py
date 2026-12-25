"""Prepare, inspect and run the 17-model Modal preview. Offline except for run --live."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess

from alpha.build import checksum
from alpha.verify import require
from ..protocol import digest
from . import modal_api, modal_grade, modal_run, paired_batch
from .batch_pilot import write


def prepare(folder, source, profile, environment):
    """Copy only the frozen worker packets from an already reviewed paired stage."""
    raw, _, original = paired_batch.verify(source)
    models = paired_batch._load(Path(__file__).with_name("modal_panel.json"))
    for job in models.values():
        bodies = [modal_api.make_body(job["repo"], json.loads(line)) for line in raw.splitlines()]
        job["body_sha256"] = digest(bodies)
    plan = dict(
        stage="modal-paired-preview-v1", release=original["release"],
        roster_sha256=original["roster_sha256"], packets_sha256=original["packets_sha256"],
        grader_sha256=original["grader_sha256"], controls_sha256=original["controls_sha256"],
        models=models, profile=profile, environment=environment, trials=1, max_tokens=None,
        requests=118, input_bound=22000, output_policy="provider_default",
        endpoint_prefix="ca-59-", api_sha256=checksum(Path(modal_api.__file__)),
    )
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


def run_existing(folder, slug):
    """Use only a matching authenticated endpoint in the approved environment."""
    plan, _ = modal_run.checked(folder, slug)
    require(not (folder / f"{slug}.lock.json").exists(), "Model already locked")
    command = [
        "modal", "endpoint", "info", plan["endpoint_prefix"] + slug, "--json",
        "--profile", plan["profile"], "--env", plan["environment"],
    ]
    info = json.loads(subprocess.check_output(command, timeout=60))
    host = modal_run.service_host(plan, slug, info)
    path = folder / f"{slug}.endpoint.json"
    if not path.exists():
        write(path, info, new=True)
    require(paired_batch._load(path)["endpoint_id"] == info["endpoint_id"], "Changed deployment")
    key, secret = (os.environ.get("MODAL_PROXY_TOKEN_" + k) for k in ("ID", "SECRET"))
    require(key and secret, "Set the Modal proxy token environment variables")
    auth = f"Bearer {key}.{secret}"
    code, data, _ = modal_run.exchange(host, auth)
    alias = modal_run.served_model(plan, slug, info)
    require(code == 200 and any(m["id"] == alias for m in data["data"]), "Model unavailable")
    modal_run.run(folder, slug, info, auth, concurrency=12 if info["serving_mode"] == "shared" else 24)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("prepare")
    create.add_argument("folder", type=Path)
    create.add_argument("--source", type=Path, required=True)
    create.add_argument("--profile", required=True)
    create.add_argument("--environment", required=True)
    actions.add_parser("status").add_argument("folder", type=Path)
    run = actions.add_parser("run")
    run.add_argument("folder", type=Path)
    run.add_argument("slug")
    run.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.folder, args.source, args.profile, args.environment)
        elif args.action == "status":
            status(args.folder)
        else:
            run_existing(args.folder, args.slug)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
