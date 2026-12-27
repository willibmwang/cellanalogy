"""Write local CSV views of the verified M1 mapping and its annotation evidence."""

from collections import Counter, defaultdict
import csv
import json

from tools.mts_minjun_cortex import GIVERS


RECEIVER = "mtg_human"
ROLES = ("A", "B", "C_X", "D_X", "C_Y", "D_Y")


def pair_views(matches, tasks):
    """Keep one pair per row, with A/B shared and X/Y in original request order."""
    for number, match in enumerate(matches, 1):
        comparison = f"CMP-{number:02d}"
        for pair in match:
            first, second = (tasks[request] for request in pair.requests)
            roles = {
                "A": first["A"], "B": first["B"],
                "C_X": first["C"], "D_X": first["D"],
                "C_Y": second["C"], "D_Y": second["D"],
            }
            row = {
                "Comparison": comparison,
                "Pair": f"{comparison}-{'M' if pair.giver == GIVERS[0] else 'R'}",
                "Giver": pair.giver,
                "Human_receiver": RECEIVER,
                "Anchor_1": pair.anchors[0], "Anchor_2": pair.anchors[1],
                "Anchor_3": pair.anchors[2], "Target_X": pair.targets[0],
                "Target_Y": pair.targets[1],
            }
            for role in ROLES:
                row[f"{role}_n"] = len(roles[role])
                row[f"{role}_rows"] = " ".join(map(str, roles[role]))
            yield row, pair, roles


def annotation_rows(views, obs):
    """Aggregate source evidence without writing donor IDs or row membership."""
    grouped = defaultdict(lambda: defaultdict(set))
    donors = defaultdict(set)
    normalized_for_row = {}
    template_support = defaultdict(Counter)
    for _, pair, roles in views:
        template = pair.anchors, pair.targets
        source_key = (*template, pair.giver)
        receiver_key = (*template, RECEIVER)
        for role, rows in roles.items():
            is_giver = role.startswith(("A", "C"))
            key = source_key if is_giver else receiver_key
            donor = pair.giver_donor if is_giver else pair.receiver_donor
            grouped[key][role].update(rows)
            for i in rows:
                if normalized_for_row.setdefault(i, donor) != donor:
                    raise ValueError("Inconsistent normalized donor for a reused cell")

        for key, donor in ((source_key, pair.giver_donor), (receiver_key, pair.receiver_donor)):
            donors[key].add(donor)

    for (*_, source), identities in donors.items():
        template_support[source].update(identities)

    cells = {key: obs[key].tolist() for key in ("batch", "donor", "cell_type", "assay")}
    for key, roles in sorted(grouped.items()):
        anchors, targets, source = key
        indices = set().union(*roles.values())
        strata = set()
        strata_by_donor = defaultdict(set)
        unparsed = set()
        for i in indices:
            donor = str(cells["donor"][i])
            batch = str(cells["batch"][i])
            # MTG combined format is donor|author dataset|author tech. Never emit the donor.
            prefix, *suffix = batch.split("|", 2)
            if prefix == donor and len(suffix) == 2 and all(suffix):
                stratum = tuple(suffix)
                strata.add(stratum)
                strata_by_donor[normalized_for_row[i]].add(stratum)
            else:
                unparsed.add(batch)

        anchor_role = "B" if source == RECEIVER else "A"
        target_role = "D" if source == RECEIVER else "C"
        labels = lambda role: sorted({str(cells["cell_type"][i]) for i in roles[role]})
        seen_anchors = labels(anchor_role)
        seen_x = labels(f"{target_role}_X")
        seen_y = labels(f"{target_role}_Y")
        if seen_anchors != sorted(anchors) or seen_x != [targets[0]] or seen_y != [targets[1]]:
            raise ValueError("Annotation audit disagrees with validated target or anchor labels")

        yield {
            "Target_X": targets[0], "Target_Y": targets[1],
            "Ordered_anchors": "; ".join(anchors), "Source": source,
            "Consensus_label_check": "Matched recorded labels for all five populations",
            "Assays": "; ".join(sorted({str(cells["assay"][i]) for i in indices})),
            "Dataset_and_tech_strata": "; ".join(f"{dataset} / {tech}" for dataset, tech in sorted(strata)),
            "Distinct_recorded_batches": len({cells["batch"][i] for i in indices}),
            "Unparsed_batch_count": len(unparsed),
            "Donors_with_multiple_recorded_strata": sum(len(s) > 1 for s in strata_by_donor.values()),
            "Distinct_normalized_donors": len(donors[key]),
            "Donors_reused_across_retained_templates": sum(
                template_support[source][donor] > 1 for donor in donors[key]
            ),
            "Recorded_pooled_label_count": sum(
                str(cells["donor"][i]).strip().lower() == "pooled" for i in indices
            ),
            "Subtype_equivalence": "Review source definitions; a shared label is annotation evidence",
            "Mixed_annotations": "Not independently assessed; no mixed-cell flag in pinned alpha metadata",
            "Physical_pooling": "Unknown; no specimen pooling field in pinned alpha metadata",
            "Cross_study_donor_links": "Requires documented identity links outside this roster",
        }


def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_inspection(output, reader, matches, tasks, include_counts=False):
    views = list(pair_views(matches, tasks))
    if not views:
        raise ValueError("The inspected mapping has no pairs")
    evidence = list(annotation_rows(views, reader.data.obs))
    write_csv(output / "pairs.csv", [row for row, _, _ in views])
    write_csv(output / "annotation-review.csv", evidence)

    if include_counts:
        with (output / "pair-counts.jsonl").open("x", encoding="utf-8") as handle:
            for row, pair, _ in views:
                for target, request in zip(("X", "Y"), pair.requests, strict=True):
                    task = tasks[request]
                    inp = reader.model_input(task)
                    record = {
                        "pair": row["Pair"], "target": target, "cell_type": task["target"],
                        "giver_panel": inp["giver"], "receiver_panel": inp["receiver"],
                        **{role: inp[role] for role in "ABC"},
                        "D": reader.reference(task).tolist(),
                    }
                    handle.write(json.dumps(record) + "\n")
