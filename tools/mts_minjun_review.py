"""Print public metadata or an aggregate-only organizer audit for M1 cortex."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from tools.mts_minjun_cortex import GIVERS


METADATA = Path(__file__).resolve().parents[1] / "alpha" / "metadata" / "cell_types.csv"
SOURCES = ("mtg_marmoset", "mtg_rhesus", "mtg_human")
CONTRASTS = (
    ("L2/3 IT_1", "L5 IT_2"),
    ("L2/3 IT_1", "Oligo_1"),
    ("L2/3 IT_3", "Sst_5"),
    ("L5 IT_2", "OPC_2"),
    ("L5 IT_2", "Oligo_1"),
    ("L5 IT_2", "Vip_2"),
)


def print_public_screen():
    coverage = {}
    with METADATA.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["source"] not in SOURCES:
                continue
            key = row["source"], row["cell_type"]
            if key in coverage:
                raise ValueError(f"Duplicate public annotation record: {key}")
            coverage[key] = int(row["receiver_target_donors"])

    print("| Target X | Target Y | Marmoset X/Y | Rhesus X/Y | Human X/Y | Public screen |")
    print("|---|---|---:|---:|---:|---|")
    for x, y in CONTRASTS:
        counts = [(coverage.get((source, x)), coverage.get((source, y)))
                  for source in SOURCES]
        displayed = ["/".join(str(n) if n is not None else "missing" for n in pair)
                     for pair in counts]
        supported = all(n is not None and n >= 3 for pair in counts for n in pair)
        status = "Marginal coverage confirmed" if supported else "Review required"
        print(f"| {x} | {y} | {' | '.join(displayed)} | {status} |")

    print("\nX/Y values are separate per-label donor counts.")
    print("Joint anchor-and-target eligibility, exact matching and exclusions: pending.")


def contrast_key(pair):
    # Aggregate the two target orientations without changing the exact join.
    return tuple(sorted(pair.targets))


def unmatched_reason(pair, opposite):
    """Return where the set of eligible opposite-species candidates becomes empty."""
    expected = pair.receiver_key()
    options = [item.receiver_key() for item in opposite if contrast_key(item) == contrast_key(pair)]
    if not options:
        return "no_eligible_opposite_pair_for_contrast"

    # receiver_key contains donor, anchors, targets, B rows, D sets, features.
    for field, reason in (
        (2, "ordered_targets"),
        (1, "ordered_anchors"),
        (0, "receiver"),
        (3, "human_b_rows"),
        (4, "human_d_sets"),
        (5, "receiver_features"),
    ):
        options = [key for key in options if key[field] == expected[field]]
        if not options:
            return reason
    raise ValueError("An exact match was omitted from the provisional join")


def template_counts(matches):
    templates = defaultdict(list)
    for left, right in matches:
        templates[left.anchors, left.targets].append((left, right))
    return [
        {
            "anchors": anchors,
            "ordered_targets": targets,
            "comparisons": len(group),
            "human_donors": len({left.receiver_donor for left, _ in group}),
            "marmoset_donors": len({left.giver_donor for left, _ in group}),
            "rhesus_donors": len({right.giver_donor for _, right in group}),
        }
        for (anchors, targets), group in sorted(templates.items())
    ]


def contrast_audit(candidates, spare_excluded, provisional, retained):
    """Reconcile each source pair by contrast without publishing private identifiers."""
    eligible_by_contrast = defaultdict(list)
    excluded_by_contrast = defaultdict(list)
    exact_by_contrast = defaultdict(list)
    retained_by_contrast = defaultdict(list)
    for pair in candidates:
        eligible_by_contrast[contrast_key(pair)].append(pair)
    for pair in spare_excluded:
        excluded_by_contrast[contrast_key(pair)].append(pair)
    for match in provisional:
        exact_by_contrast[contrast_key(match[0])].append(match)
    for match in retained:
        retained_by_contrast[contrast_key(match[0])].append(match)

    report = []
    keys = eligible_by_contrast.keys() | excluded_by_contrast.keys()
    expected_keys = {tuple(sorted(pair)) for pair in CONTRASTS}
    for key in sorted(keys | expected_keys):
        eligible = eligible_by_contrast[key]
        excluded = excluded_by_contrast[key]
        exact = exact_by_contrast[key]
        final = retained_by_contrast[key]
        joined = {pair for match in exact for pair in match}
        reasons = Counter(
            unmatched_reason(pair, [other for other in eligible if other.giver != pair.giver])
            for pair in eligible if pair not in joined
        )
        incoming = Counter(pair.giver for pair in (*eligible, *excluded))
        exact_templates = template_counts(exact)
        final_templates = template_counts(final)
        report.append(dict(
            targets=key, listed_candidate=key in expected_keys,
            marmoset_pairs=incoming[GIVERS[0]], rhesus_pairs=incoming[GIVERS[1]],
            spare_excluded_pairs=len(excluded), unmatched_source_pairs=sum(reasons.values()),
            exact_comparisons=len(exact), donor_floor_excluded_comparisons=len(exact) - len(final),
            donor_floor_excluded_templates=len(exact_templates) - len(final_templates),
            retained_comparisons=len(final), unmatched_reasons=dict(reasons),
            retained_templates=final_templates,
        ))
    return report


def print_organizer_audit(report):
    print("| Targets | Listed | Marmoset pairs | Rhesus pairs | Spare excluded | Unmatched | Exact comparisons | Donor-floor exclusions | Retained comparisons |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for row in report:
        fields = (
            " vs ".join(row["targets"]), "yes" if row["listed_candidate"] else "no",
            row["marmoset_pairs"], row["rhesus_pairs"], row["spare_excluded_pairs"],
            row["unmatched_source_pairs"], row["exact_comparisons"],
            row["donor_floor_excluded_comparisons"], row["retained_comparisons"],
        )
        print("| " + " | ".join(map(str, fields)) + " |")

    print("\nUnmatched source pairs by first check with no eligible counterpart:")
    for row in report:
        if row["unmatched_reasons"]:
            reasons = ", ".join(f"{reason}={count}" for reason, count in sorted(row["unmatched_reasons"].items()))
            print(f"- {' vs '.join(row['targets'])}: {reasons}")

    print("\nRetained templates: ordered anchors and donor counts (marmoset / rhesus / human)")
    for row in report:
        for template in row["retained_templates"]:
            counts = "/".join(str(template[k]) for k in ("marmoset_donors", "rhesus_donors", "human_donors"))
            anchors = ", ".join(template["anchors"])
            targets = " vs ".join(template["ordered_targets"])
            print(f"- {targets} | {anchors} | {counts} | {template['comparisons']} comparisons")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, help="Aggregate contrast-review.json from the organizer")
    args = parser.parse_args()
    if args.audit is None:
        print_public_screen()
    else:
        print_organizer_audit(json.loads(args.audit.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
