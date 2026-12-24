"""Measure coverage directly from a combined matrix and its organizer task index."""

from collections import Counter, defaultdict
import csv
import json
from statistics import median

from .donor_controls import index as control_index
from .export import Reader
from .inventory import inventory


def donor_key(source, donor):
    # GEO GSE194122 has the same biological donors in both site 1 assays.
    return ("bmmc" if source in {"bmmc_cite", "bmmc_multiome"} else source, donor)


def table(path, rows):
    with path.open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def describe(reader, output):
    output.mkdir(exist_ok=True, parents=True)
    obs = reader.data.obs
    types = list(inventory(reader))
    table(output / "cell_types.csv", types)
    donors = obs.donor.tolist()
    species = obs.species.tolist()
    receiver_types = defaultdict(set)
    receiver_episodes = Counter()
    visible, hidden = set(), set()
    repeats = Counter()
    directed_templates = set()
    fixed_ac = defaultdict(set)
    human_templates = defaultdict(set)
    giver_support = defaultdict(set)
    human_refs = set()
    human_episodes = 0
    index = list(zip(obs.source, donors, obs.cell_type))
    for t in reader.tasks():
        directed_templates.add(
            (t["giver"], t["receiver"], tuple(t["modalities"]), tuple(t["anchors"]), t["target"])
        )
        for role in "ABC":
            visible.update(t[role])
        hidden.update(t["D"])
        ref = tuple(sorted(t["D"]))
        repeats[ref] += 1
        src, donor, group = index[ref[0]]
        receiver_types[src, donor].add(group)
        receiver_episodes[src, donor] += 1
        if t["track"] == "species" and species[ref[0]] == "Human":
            human_episodes += 1
            human_refs.add((src, donor, group))
            template = (t["giver"], src, tuple(t["anchors"]), t["target"])
            human_templates[template].add(donor_key(src, donor))
            giver_support[template].add(donor_key(t["giver"], donors[t["A"][0]]))
            fixed_ac[template, tuple(t["A"]), tuple(t["C"])].add(donor_key(src, donor))
    if visible.intersection(hidden):
        raise ValueError("Hidden row appeared in a model context")
    remaining = Counter(k for i, k in enumerate(index) if i not in visible and i not in hidden)
    entries = []
    by_species = defaultdict(set)
    sources = []
    for name, frame in obs.groupby("source", observed=True, sort=True):
        rows = [r for r in types if r["source"] == name]
        targeted = [r for r in rows if r["receiver_target_episodes"]]
        sp = frame.species.iloc[0]
        sources.append(
            dict(
                source=name,
                species=sp,
                tissue=frame.tissue.iloc[0],
                assay=frame.assay.iloc[0],
                cells=len(frame),
                donors=frame.donor.nunique(),
                labels=len(rows),
                target_labels=len(targeted),
                anchor_only_labels=len(rows) - len(targeted),
                min_donors_per_label=min(r["donors"] for r in rows),
                min_donors_per_target=min((r["receiver_target_donors"] for r in targeted), default=0),
                donor_targets=sum(r["receiver_target_donors"] for r in rows),
                receiver_episodes=sum(r["receiver_target_episodes"] for r in rows),
            )
        )
        for donor, part in frame.groupby("donor", observed=True, sort=True):
            key = donor_key(name, donor)
            by_species[sp].add(key)
            entries.append(
                (
                    key,
                    dict(
                        source=name,
                        species=sp,
                        tissue=frame.tissue.iloc[0],
                        cells=len(part),
                        labels=part.cell_type.nunique(),
                        target_labels=len(receiver_types[name, donor]),
                        receiver_episodes=receiver_episodes[name, donor],
                    ),
                )
            )
    numbers = {k: f"D{i:03}" for i, k in enumerate(sorted(set(k for k, _ in entries)), 1)}
    table(output / "sources.csv", sources)
    table(output / "donors.csv", [dict(study_donor=numbers[k], **r) for k, r in entries])
    by_species_rows = []
    for sp, individuals in sorted(by_species.items()):
        group = [r for r in types if r["species"] == sp]
        labels = {r["cell_type"] for r in group}
        targets = {r["cell_type"] for r in group if r["receiver_target_episodes"]}
        by_species_rows.append(
            dict(
                species=sp,
                sources=len({r["source"] for r in group}),
                cells=sum(r["cells"] for r in group),
                study_donors=len(individuals),
                labels=len(labels),
                target_labels=len(targets),
                anchor_only_labels=len(labels - targets),
                receiver_episodes=sum(r["receiver_target_episodes"] for r in group),
            )
        )
    table(output / "species.csv", by_species_rows)
    if human_templates:
        table(
            output / "human_receiver_templates.csv",
            [
                dict(
                    giver=k[0],
                    receiver=k[1],
                    anchor_1=k[2][0],
                    anchor_2=k[2][1],
                    anchor_3=k[2][2],
                    target=k[3],
                    giver_donors=len(giver_support[k]),
                    receiver_donors=len(v),
                )
                for k, v in sorted(human_templates.items())
            ],
        )
    all_types = {r["cell_type"] for r in types}
    targets = {r["cell_type"] for r in types if r["receiver_target_episodes"]}
    result = dict(
        version=reader.data.uns["release"],
        rows=len(obs),
        sources=len(sources),
        species_donors={k: len(v) for k, v in sorted(by_species.items())},
        source_donor_entries=len(entries),
        study_donors=len(numbers),
        distinct_label_strings=len(all_types),
        target_labels=len(targets),
        anchor_only_labels=len(all_types - targets),
        source_label_entries=len(types),
        source_targets=sum(r["target_labels"] for r in sources),
        source_targets_with_exactly_three_donors=sum(r["receiver_target_donors"] == 3 for r in types),
        min_donors_per_source_label=min(r["donors"] for r in types),
        episodes=sum(repeats.values()),
        directed_templates=len(directed_templates),
        visible_rows=len(visible),
        hidden_rows=len(hidden),
        source_donor_target_groups=sum(r["donor_targets"] for r in sources),
        distinct_reference_sets=len(repeats),
        median_reference_reuse=median(repeats.values()),
        max_reference_reuse=max(repeats.values()),
        groups_with_eight_more_unused_rows=sum(remaining[index[ref[0]]] >= 8 for ref in repeats),
        cross_species_human_receiver=dict(
            episodes=human_episodes,
            donors=len({donor_key(s, d) for s, d, _ in human_refs}),
            source_donor_targets=len(human_refs),
            templates=len(human_templates),
            templates_with_exactly_three_donors=sum(len(x) == 3 for x in human_templates.values()),
            templates_with_six_or_more_receivers=sum(len(x) >= 6 for x in human_templates.values()),
            templates_with_six_or_more_each_side=sum(
                min(len(v), len(giver_support[k])) >= 6 for k, v in human_templates.items()
            ),
            fixed_ac_groups_with_at_least_two_donors=sum(len(x) >= 2 for x in fixed_ac.values()),
            fixed_ac_groups_with_at_least_three_donors=sum(len(x) >= 3 for x in fixed_ac.values()),
            possible_one_giver_per_template_episodes=sum(map(len, human_templates.values())),
        ),
    )
    controls = list(control_index(reader))
    if controls:
        table(output / "donor_controls.csv", controls)
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    reader = Reader()
    print(json.dumps(describe(reader, reader.path / "metadata"), indent=2))


if __name__ == "__main__":
    main()
