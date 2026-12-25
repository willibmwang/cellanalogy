"""Run approved CellAnalogy inference through a private, temporary Modal App."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from alpha.verify import require
from ..protocol import digest, encode
from . import modal_format, modal_grade, modal_run, modal_worker, paired_batch as batch
from .batch_pilot import write


def manifest(folder, services):
    """Only endpoint routing and checksums go in the image, never the packets."""
    _, plan = modal_grade._stage(folder)
    targets = {}
    for slug, info in services.items():
        current, bodies = modal_run.checked(folder, slug, info)
        require(current == plan, "Plan changed")
        host = modal_run.service_host(plan, slug, info)
        alias = modal_run.served_model(plan, slug, info)
        require(not (folder / f"{slug}.lock.json").exists(), "Model already locked")
        receipt = folder / f"{slug}.endpoint.json"
        if not receipt.exists():
            write(receipt, info, new=True)
        require(batch._load(receipt)["endpoint_id"] == info["endpoint_id"], "Changed deployment")
        directory = folder / slug
        if directory.exists():
            batch._check_directory(directory)
        assignments = {}
        for i, body in enumerate(bodies):
            expected = digest(dict(body, model=alias))
            result = directory / f"{i:03d}.json"
            if result.exists():
                require(batch._load(result)["body_sha256"] == expected, "Changed completed request")
            elif not (directory / f"{i:03d}.pending").exists():
                assignments[str(i)] = expected
        targets[slug] = dict(host=host, alias=alias, assignments=assignments)
    require(targets, "Select at least one model")
    return plan, targets


@contextmanager
def session(plan, targets, auth):
    """Open a single App with a temporary authorization and replay guard."""
    require(os.environ.get("MODAL_PROFILE") == plan["profile"], "Unexpected Modal profile")
    require(auth and auth.startswith("Bearer "), "Missing proxy authorization")
    import modal

    env = plan["environment"]
    app = modal.App("cellanalogy", include_source=False)
    source = Path(__file__).resolve().parents[2]
    image = modal.Image.debian_slim(python_version="3.13")
    for file in ("evaluation/__init__.py", "evaluation/gateway/__init__.py",
                 "evaluation/gateway/adapter.py", "evaluation/gateway/modal_api.py",
                 "evaluation/gateway/modal_worker.py"):
        image = image.add_local_file(source / file, "/root/" + file)
    streaming = plan.get("output_policy") == modal_format.STREAM_POLICY
    if streaming:
        file = "evaluation/gateway/modal_stream.py"
        image = image.add_local_file(source / file, "/root/" + file)
    with TemporaryDirectory() as tmp, modal.Dict.ephemeral(environment_name=env) as claims:
        path = Path(tmp) / "assignments.json"
        path.write_bytes(encode(targets))
        image = image.add_local_file(path, "/root/evaluation/gateway/assignments.json")
        secret = modal.Secret.from_dict({"CA_PROXY_AUTH": auth, "CA_CLAIM_ID": claims.object_id})
        remote = app.function(
            image=image, secrets=[secret], retries=0, timeout=3900 if streaming else 1900, allow_pickle=False,
            min_containers=0, max_containers=2 * len(targets), scaledown_window=60,
        )(modal.concurrent(max_inputs=2 if streaming else 12)(modal_worker.generate))
        with app.run(environment_name=env):
            print("CellAnalogy App", app.get_dashboard_url(), flush=True)
            yield remote


def probe(remote, slug):
    """A models listing checks transport and identity without a generation."""
    # The control plane can report a live endpoint while the GPU is still loading.
    deadline = time.monotonic() + 1200
    while True:
        result = remote.remote(slug, -1, None)
        if result == {"available": True}:
            return
        require(result == {"available": False, "transient": True}, "Model unavailable")
        require(time.monotonic() < deadline, "Model startup timed out")
        time.sleep(15)


def collect(folder, slug, info, remote):
    """The local controller remains the sole writer of reservations and predictions."""
    where = folder / slug
    require(not (folder / f"{slug}.lock.json").exists(), "Model already locked")
    require(not any(where.glob("*.pending")), "Reconcile active reservations before handoff")
    plan, _ = modal_run.checked(folder, slug)
    streaming = plan.get("output_policy") == modal_format.STREAM_POLICY
    parallel = 12 if info["serving_mode"] == "shared" else 24
    probe(remote, slug)
    return modal_run.run(
        folder, slug, info, None, seconds=modal_run.stream_window(plan) if streaming else 10800,
        concurrency=plan["concurrency"] if streaming else parallel,
        submit=lambda index, body: remote.remote(slug, index, body),
    )


def launch(folder, slugs, *, live):
    """Use a single CellAnalogy App for every selected endpoint."""
    _, plan = modal_grade._stage(folder)
    require(slugs and len(set(slugs)) == len(slugs), "Select distinct models")
    os.environ["MODAL_PROFILE"] = plan["profile"]
    services = {}
    for slug in slugs:
        require(slug in plan["models"], "Unknown model")
        require(not any((folder / slug).glob("*.pending")), "Unresolved requests")
        modal_run.checked(folder, slug)
        services[slug] = json.loads(subprocess.check_output([
            sys.executable, "-m", "modal", "endpoint", "info", plan["endpoint_prefix"] + slug, "--json",
            "--profile", plan["profile"], "--env", plan["environment"],
        ], timeout=60))
    plan, targets = manifest(folder, services)
    key, secret = (os.environ.get("MODAL_PROXY_TOKEN_" + k) for k in ("ID", "SECRET"))
    require(key and secret, "Set the Modal proxy token environment variables")
    with session(plan, targets, f"Bearer {key}.{secret}") as remote:
        def execute(slug):
            if live:
                collect(folder, slug, services[slug], remote)
            else:
                probe(remote, slug)
                print(slug, "available")

        with ThreadPoolExecutor(len(services)) as pool:
            list(pool.map(execute, services))
