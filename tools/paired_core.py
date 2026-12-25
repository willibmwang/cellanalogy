"""Build the selected development pair index offline. Only coverage.csv is public."""

import argparse
from collections import defaultdict
import csv
import io
import json
from pathlib import Path

from alpha.build import checksum
from alpha.coverage import donor_key
from alpha.export import Reader
from alpha.verify import require, verify
from evaluation.calibration import pools
from evaluation.pilot_catalog import request_packet
from evaluation.protocol import Case, Episode, assignments, digest, direction, encode
from evaluation.runner import snapshot
from tools.reconstruct_pairs import menus

ROOT = Path(__file__).resolve().parents[1]


def family(reader, task):
    if task["track"] == "modality":
        return "cross-assay"
    if reader.sources[task["receiver"]]["species"] == "Human":
        return "animal-human"
    if reader.sources[task["giver"]]["species"] == "Human":
        return "human-animal"
    return "animal-animal"


def build(reader):
    """Select by row membership alone, then hash the exact frozen request for each component."""
    release = snapshot(reader)
    pinned = json.loads((ROOT / "alpha/releases/alpha-003.json").read_bytes())
    require(release["manifest_sha256"] == digest(pinned), "Expected alpha-003 development")
    tasks = list(reader.tasks())
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    spare = pools(reader, tasks)
    pilot = [Episode(reader, c) for c in assignments(tasks, reader, "pilot")]
    pilot_inputs = {digest(request_packet(ep)) for ep in pilot}
    pilot_refs = {tuple(ep.case.matched["D"]) for ep in pilot}
    components, cache, pairs = {}, {}, set()
    groups = defaultdict(list)

    def component(t):
        if t["id"] not in cache:
            ep = Episode(reader, Case(t, t))
            # Only A/B/C go through the worker serializer. D remains an organizer row index.
            key = digest(request_packet(ep))
            saved = components.setdefault(key, t)
            require(saved == t, "Different assignments serialize to the same input")
            cache[t["id"]] = (key, digest(ep.support()))
        return cache[t["id"]]

    for menu in menus(tasks, donors, spare):
        for first, second in menu.pairs((len(menu.left), len(menu.right))):
            (x, sx), (y, sy) = component(first), component(second)
            require(sx == sy and first["target"] != second["target"], "Invalid matched pair")
            require(x != y and (x, y) not in pairs and (y, x) not in pairs, "Repeated pair")
            pairs.add((x, y))
            arm = family(reader, first)
            tissue = obs.tissue.iat[first["A"][0]]
            for bucket in [
                ("all", "", "", ""),
                ("family", arm, "", ""),
                ("direction", arm, tissue, menu.domain),
            ]:
                groups[bucket].append((x, y, sx))

    # Shared components occur once in the index. A pair still always uses two forecasts.
    verify(reader.data, list(components.values()))
    result = []
    for (level, arm, tissue, domain), links in groups.items():
        keys = {k for x, y, _ in links for k in (x, y)}
        items = [components[k] for k in keys]
        references = {tuple(t["D"]) for t in items}
        contrasts = {
            (direction(components[x]), components[x]["target"], components[y]["target"])
            for x, y, _ in links
        }
        templates = {
            (
                direction(components[x]),
                tuple(components[x]["anchors"]),
                components[x]["target"],
                components[y]["target"],
            )
            for x, y, _ in links
        }
        result.append(
            dict(
                level=level,
                family=arm,
                tissue=tissue,
                direction=domain,
                directions=len({direction(t) for t in items}),
                contrasts=len(contrasts),
                templates=len(templates),
                pairs=len(links),
                input_slots=2 * len(links),
                distinct_inputs=len(keys),
                supports=len({s for _, _, s in links}),
                target_labels=len({t["target"] for t in items}),
                study_donors=len({donors[t[k][0]] for t in items for k in "AB"}),
                receiver_donors=len({donors[t["B"][0]] for t in items}),
                hidden_row_sets=len(references),
                pilot_inputs=len(keys & pilot_inputs),
                pairs_with_pilot_input=sum(
                    x in pilot_inputs or y in pilot_inputs for x, y, _ in links
                ),
                pilot_hidden_row_sets=len(references & pilot_refs),
            )
        )
    result.sort(
        key=lambda r: (
            ["all", "family", "direction"].index(r["level"]),
            r["family"],
            r["direction"],
        )
    )
    return release, sorted(pairs), components, result


def coverage(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def write_index(output, release, pairs, components, table):
    """Refuse to overwrite an earlier index. Never publish the organizer files."""
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    (output / "coverage.csv").write_bytes(table)
    with (output / "components.jsonl").open("xb") as f:
        for key in sorted(components):
            f.write(encode(dict(request_sha256=key, task=components[key])) + b"\n")
    with (output / "pairs.jsonl").open("xb") as f:
        for x, y in pairs:
            f.write(encode(dict(first=x, second=y)) + b"\n")
    files = {
        name: checksum(output / name)
        for name in ("coverage.csv", "components.jsonl", "pairs.jsonl")
    }
    (output / "manifest.json").write_bytes(encode(dict(**release, files=files)) + b"\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, help="New private organizer directory under runs/")
    args = cli.parse_args()
    release, pairs, components, rows = build(Reader())
    table = coverage(rows)
    if args.output:
        write_index(args.output, release, pairs, components, table)
    print(table.decode(), end="")
