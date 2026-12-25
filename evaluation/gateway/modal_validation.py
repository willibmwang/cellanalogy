"""Offline gate for the five-model synthetic check, independent of measured predictions."""

import argparse
from pathlib import Path

from alpha.build import checksum
from alpha.verify import require
from ..protocol import digest
from . import modal_format, modal_stream, paired_batch as batch

MODELS = ("deepseek-1214", "glm53-flash", "inkling-2", "qwen38-27b", "nemotron-ultra")


def controls(alias):
    """Use the same output policy as the measured trial and synthetic A/B/C cells only."""
    return {
        track: modal_format.streaming_body(body)
        for track, mode, body in modal_format.cases(alias) if mode == "original"
    }


def inspect(root, plan):
    """Reconstruct every approved control digest. A missing or failed request blocks scaling."""
    batch._check_directory(root)
    require(plan["output_policy"] == modal_format.STREAM_POLICY and plan["concurrency"] == 2
            and plan["stream_sha256"] == checksum(Path(modal_stream.__file__)),
            "Expected the prepared streaming trial")
    report = {}
    for slug in MODELS:
        where = root / "counts" / slug
        if not (where / "manifest.json").exists():
            report[slug] = {track: "waiting" for track in modal_format.TRACKS}
            continue
        batch._check_directory(where)
        manifest = batch._load(where / "manifest.json")
        service = batch._load(root / f"{slug}.endpoint.json")
        model = plan["models"][slug]
        alias = service["name"] if model["mode"] == "dedicated" else model["repo"]
        require(
            service["environment_name"] == plan["environment"]
            and service["repo_id"] == model["repo"] and service["serving_mode"] == model["mode"]
            and service["requires_proxy_auth"] is True and service["endpoint_id"] == manifest["id"]
            and service["revision"] == manifest["revision"]
            and manifest["policy"] == plan["output_policy"] and manifest["concurrency"] == 2
            and manifest["stream_hash"] == plan["stream_sha256"],
            "Unexpected synthetic service or transport",
        )
        requests = controls(alias)
        hashes = {str(i): digest(body) for i, body in enumerate(requests.values())}
        require(hashes == manifest["assignments"], "Changed synthetic controls")
        results = report[slug] = {}
        for i, track in enumerate(requests):
            path = where / f"{track}.json"
            if (where / f"{track}.pending").exists() or not path.exists():
                results[track] = "pending" if path.with_suffix(".pending").exists() else "waiting"
                continue
            record = batch._load(path)
            require(record["model"] == slug and record["track"] == track
                    and hashes[str(i)] == record["body_sha256"], "Changed synthetic receipt")
            status = record["outcome"]
            if status == "ok":
                timing = record["timing"]
                require(record["http"] == 200 and timing["events"] > 0
                        and 0 <= timing["first_data_s"] <= timing["first_content_s"]
                        <= timing["elapsed_s"] <= plan["wall_seconds"]
                        and "timeout_phase" not in timing, "Incomplete stream")
            results[track] = status
    return report


def passed(report):
    return (set(report) == set(MODELS)
            and all(set(rows) == set(modal_format.TRACKS)
                    and all(value == "ok" for value in rows.values()) for rows in report.values()))


def check_trial(folder, plan, review, slug, service=None):
    """Check the sibling control directory before dispatch, including on resume."""
    name = review.get("control_directory")
    require(isinstance(name, str) and name not in ("", ".", "..") and Path(name).name == name,
            "Expected a sibling control directory")
    root = folder.parent / name
    require(passed(inspect(root, plan)), "Expected all 15 valid controls")
    if slug in MODELS and service is not None:
        reference = batch._load(root / f"{slug}.endpoint.json")
        require(service["revision"] == reference["revision"], "Changed control revision")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controls", type=Path)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    report = inspect(args.controls, batch._load(args.trial / "plan.json"))
    for slug, outcomes in report.items():
        print(slug, " ".join(f"{track}={status}" for track, status in outcomes.items()))
    if not passed(report):
        parser.exit(1, "Blocked until all 15 controls pass\n")
    print("Ready for the separate pilot")


if __name__ == "__main__":
    main()
