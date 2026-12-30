"""Build the private M1 cortex mapping from a verified development pair index."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path

from tools.mts_minjun_cortex import CortexPair, GIVERS, match_cortex_pairs
from tools.mts_minjun_review import contrast_audit


ROOT = Path(__file__).resolve().parents[1]
RECEIVER = "mtg_human"


@dataclass(frozen=True)
class Cell:
    source: str
    donor: str
    label: str


def load_aliases(records):
    """Read explicit, source-scoped aliases that point directly to a canonical ID."""
    aliases = {}
    for row in records:
        source, alias, canonical = (row[k] for k in ("source", "alias", "canonical"))
        if source not in (*GIVERS, RECEIVER) or not all(
            isinstance(value, str) and value.strip() for value in (alias, canonical)
        ):
            raise ValueError("Invalid cortex donor alias")
        key = source, alias
        if alias == canonical or key in aliases:
            raise ValueError("Duplicate or self-referencing donor alias")
        aliases[key] = canonical
    if any((source, canonical) in aliases for (source, _), canonical in aliases.items()):
        raise ValueError("Donor aliases must point directly to a canonical ID")
    return aliases


def validate_pair(first, second, requests, cells, panel, donor, spare):
    """Return a normalized pair and whether both targets have eight spare cells."""
    giver = first["giver"]
    anchors = tuple(first["anchors"])
    if len(anchors) != 3 or len(set(anchors)) != 3:
        raise ValueError("Expected three distinct anchors")
    if any(first[key] != second[key] for key in ("giver", "receiver", "modalities", "A", "B", "anchors")):
        raise ValueError("Pair does not share identical ordered anchors and domains")

    targets = tuple(task["target"] for task in (first, second))
    if targets[0] == targets[1] or set(targets) & set(anchors):
        raise ValueError("Expected two distinct targets outside the anchors")

    visible, hidden = set(), set()
    roles = {"A": giver, "B": RECEIVER, "C": giver, "D": RECEIVER}
    expected_lengths = dict(A=32, B=32, C=16, D=8)
    anchor_labels = tuple(label for label, count in zip(anchors, (11, 11, 10))
                          for _ in range(count))
    identities = {}
    for task in (first, second):
        for role, source in roles.items():
            rows = task[role]
            if len(rows) != expected_lengths[role] or len(set(rows)) != len(rows):
                raise ValueError("Unexpected row count or duplicate cell")
            if any(type(i) is not int or not 0 <= i < len(cells) for i in rows):
                raise ValueError("Invalid cell row")
            expected_labels = anchor_labels if role in "AB" else (task["target"],) * len(rows)
            if any(cells[i].source != source or cells[i].label != label
                   for i, label in zip(rows, expected_labels)):
                raise ValueError("Cell source or label disagrees with pair metadata")
            observed_donors = {donor(cells[i]) for i in rows}
            identity = identities.setdefault(source, donor(cells[rows[0]]))
            if observed_donors != {identity}:
                raise ValueError("Inconsistent donor within pair")
            (hidden if role == "D" else visible).update(rows)

    if visible & hidden:
        raise ValueError("Visible and hidden rows overlap")

    features = tuple(panel(first))
    if len(features) != 64 or len(set(features)) != 64 or features != tuple(panel(second)):
        raise ValueError("Expected the same 64 ordered receiver features")

    pair = CortexPair(
        giver=giver, giver_donor=identities[giver], receiver_donor=identities[RECEIVER],
        anchors=anchors, targets=targets, b_rows=tuple(first["B"]),
        d_rows=(tuple(first["D"]), tuple(second["D"])),
        receiver_features=features, requests=requests,
    )
    # Pools use each D group as a lookup; the eight hidden D rows are not spares.
    eligible = all(len(set(spare[task["D"][0]])) >= 8 for task in (first, second))
    return pair, eligible


def mapping_rows(matches, digest):
    for left, right in matches:
        comparison_id = digest(["m1-cortex-development", left.requests, right.requests])
        for pair in (left, right):
            yield dict(comparison_id=comparison_id, giver=pair.giver,
                       split="development", first=pair.requests[0], second=pair.requests[1])


def records(path):
    with path.open(encoding="utf-8") as handle:
        yield from map(json.loads, handle)


def verified_cortex(release, index, alias_path=None):
    """Rebuild the verified M1 comparisons in memory for the index and M3 panel audit."""
    from alpha.build import checksum
    from alpha.coverage import donor_key
    from alpha.export import Reader
    from evaluation.calibration import pools
    from evaluation.protocol import digest
    from evaluation.runner import snapshot

    pinned = json.loads((ROOT / "alpha/releases/alpha-003.json").read_text())
    manifest = json.loads((index / "manifest.json").read_text())
    if manifest["manifest_sha256"] != digest(pinned):
        raise ValueError("Expected the pinned alpha-003 index")
    for name in ("coverage.csv", "components.jsonl", "pairs.jsonl"):
        if checksum(index / name) != manifest["files"][name]:
            raise ValueError(f"Index checksum mismatch: {name}")
    if (index / "coverage.csv").read_bytes() != (ROOT / "alpha/metadata/paired_core.csv").read_bytes():
        raise ValueError("Index coverage disagrees with published metadata")

    reader = Reader(release)
    if snapshot(reader) != {k: manifest[k] for k in ("release", "manifest_sha256")}:
        raise ValueError("Pair index and local release do not match")

    aliases = load_aliases(json.loads(alias_path.read_text()) if alias_path else [])
    obs = reader.data.obs
    cells = [Cell(str(source), str(donor), str(label))
             for source, donor, label in zip(obs.source, obs.donor, obs.cell_type)]
    known = {(cell.source, cell.donor) for cell in cells}
    if any(key not in known or (key[0], canonical) not in known
           for key, canonical in aliases.items()):
        raise ValueError("Alias or canonical donor is missing from the verified release")

    def donor(cell):
        source, canonical = donor_key(
            cell.source, aliases.get((cell.source, cell.donor), cell.donor)
        )
        return json.dumps([source, canonical])

    def panel(task):
        spec, _, _ = reader.panel(task, 1, 64)
        return spec["feature_ids"]

    tasks = {}
    for record in records(index / "components.jsonl"):
        key = record["request_sha256"]
        if key in tasks:
            raise ValueError("Duplicate component key")
        tasks[key] = record["task"]

    spare = pools(reader, [*reader.tasks(), *tasks.values()])
    candidates, spare_excluded, seen, counts = [], [], set(), Counter()
    for link in records(index / "pairs.jsonl"):
        requests = link["first"], link["second"]
        unordered = frozenset(requests)
        if len(unordered) != 2 or unordered in seen:
            raise ValueError("Duplicate or self-paired requests")
        if not unordered <= tasks.keys():
            raise ValueError("Unresolved pair link")
        seen.add(unordered)
        first, second = (tasks[key] for key in requests)
        if not any(task["giver"] in GIVERS and task["receiver"] == RECEIVER
                   for task in (first, second)):
            continue
        if first["giver"] not in GIVERS or first["receiver"] != RECEIVER or first["modalities"] != ["rna", "rna"]:
            raise ValueError("Unexpected cortex pair direction")

        counts["cortex_pairs_entering"] += 1
        pair, eligible = validate_pair(first, second, requests, cells, panel, donor, spare)
        if eligible:
            candidates.append(pair)
        else:
            spare_excluded.append(pair)
            counts["pairs_excluded_for_spare_cells"] += 1

    provisional = match_cortex_pairs(candidates, minimum_donors=1)
    matches = match_cortex_pairs(candidates)
    counts.update({
        "unmatched_source_pairs": len(candidates) - 2 * len(provisional),
        "comparisons_excluded_by_donor_floor": len(provisional) - len(matches),
    })
    audit = contrast_audit(candidates, spare_excluded, provisional, matches)
    return reader, tasks, matches, counts, audit


def run(release, index, output, alias_path, inspect_mapping=None, include_counts=False,
        verify_handoff=False):
    from evaluation.protocol import digest

    reader, tasks, matches, counts, audit = verified_cortex(release, index, alias_path)
    rows = list(mapping_rows(matches, digest))
    if inspect_mapping is not None and list(records(inspect_mapping)) != rows:
        raise ValueError("Rebuilt mapping differs from the mapping requested for inspection")
    counts.update({
        "retained_comparisons": len(matches),
        "retained_source_pairs": len(rows),
        "distinct_requests": len({row[k] for row in rows for k in ("first", "second")}),
    })

    output = output.resolve()
    if not output.is_relative_to(ROOT / "runs"):
        raise ValueError("Write the private mapping to a new directory under runs/")
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    with (output / "comparison.jsonl").open("x", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    if verify_handoff:
        from tools.mts_handoff import check_handoff

        counts["handoff_requests"] = check_handoff(reader, tasks, records(output / "comparison.jsonl"))
    (output / "contrast-review.json").write_text(
        json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if inspect_mapping is not None:
        from tools.mts_minjun_inspect import write_inspection

        write_inspection(output, reader, matches, tasks, include_counts)
    counts.setdefault("pairs_excluded_for_spare_cells", 0)
    print(json.dumps(dict(counts), indent=2, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--aliases", type=Path, help="Private JSON list of verified donor aliases")
    parser.add_argument("--inspect-mapping", type=Path,
                        help="Verified prior comparison.jsonl to reproduce and inspect locally")
    parser.add_argument("--include-counts", action="store_true",
                        help="Also export private 64-feature count matrices (requires --inspect-mapping)")
    parser.add_argument("--check-handoff", action="store_true",
                        help="Run offline selector, packet and identical-forecast checks")
    args = parser.parse_args()
    if args.include_counts and args.inspect_mapping is None:
        parser.error("--include-counts requires --inspect-mapping")
    run(args.release, args.index, args.output, args.aliases,
        args.inspect_mapping, args.include_counts, args.check_handoff)


if __name__ == "__main__":
    main()
