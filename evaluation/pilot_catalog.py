"""Export a private organizer index and the corresponding frozen pilot requests offline."""

import argparse
import csv
import json
from pathlib import Path

from alpha.coverage import donor_key
from alpha.export import Reader
from .gateway.adapter import messages
from .protocol import Episode, assignments, encode
from .runner import frozen_prefix, snapshot


def request_packet(episode):
    # Preserve the runner's sorted support serialization before inserting C.
    state = json.loads(encode(frozen_prefix(episode.support())))
    user = json.dumps(
        {"support": state["support"], "query": {"C": episode.query()["C"]}},
        separators=(",", ":"),
        allow_nan=False,
    )
    packet = {"messages": [
        {"role": "system", "content": state["system"]},
        {"role": "user", "content": user},
    ]}
    messages(packet, "predict")  # Apply the same input checks as the live adapter.
    return packet


def catalog(reader):
    snapshot(reader)
    obs = reader.data.obs
    # Match alpha.coverage across the entire release, including the shared marrow donors.
    keys = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    aliases = {key: f"D{i:03}" for i, key in enumerate(sorted(set(keys)), 1)}
    labels = {
        (source, code): group.label.iloc[0]
        for (source, code), group in obs.groupby(["source", "cell_type"], observed=True)
    }
    for number, case in enumerate(assignments(reader.tasks(), reader, "pilot"), 1):
        task = case.matched
        episode = Episode(reader, case)
        source, dest = task["giver"], task["receiver"]
        row = dict(task=number, episode_id=task["id"], track=task["track"], tissue=episode.tissue)
        for side, name, role, spec in (
            ("giver", source, "A", episode.source),
            ("receiver", dest, "B", episode.dest),
        ):
            row[side + "_source"] = name
            row[side + "_donor"] = aliases[keys[task[role][0]]]
            for field in ("species", "assay", "modality"):
                row[side + "_" + field] = spec[field]
        for i, code in enumerate(task["anchors"], 1):
            row[f"anchor_{i}"] = labels[source, code]
            row[f"anchor_{i}_id"] = code
        row["target"] = labels[dest, task["target"]]
        row["target_id"] = task["target"]
        yield row, request_packet(episode)


def export(reader, output):
    rows = list(catalog(reader))
    if not rows:
        raise ValueError("Empty pilot")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (output / "tasks.csv").open("x", newline="", encoding="utf-8") as index, (
        output / "requests.jsonl"
    ).open("xb") as stream:
        table = csv.DictWriter(index, fieldnames=list(rows[0][0]))
        table.writeheader()
        for row, packet in rows:
            table.writerow(row)
            stream.write(encode(packet) + b"\n")
    return len(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="New private directory outside version control")
    args = cli.parse_args()
    print(f"Exported {export(Reader(), args.output)} pilot tasks to {args.output}")
