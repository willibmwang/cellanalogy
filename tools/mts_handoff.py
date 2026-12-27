"""Offline handoff from the private M1 comparison roster to the selector and grader."""

from alpha.verify import require
from tools.mts_minjun_cortex import GIVERS


def check_handoff(reader, tasks, rows):
    """Check the mapping against the existing APIs without launching model calls."""
    from evaluation.gateway.adapter import messages
    from evaluation.paired import Pair
    from evaluation.paired_score import score
    from evaluation.pilot_catalog import request_packet
    from evaluation.protocol import Case, Episode, digest, direction
    from evaluation.rehearsal.practice import checkpoints, decide, play

    def policy(view):
        messages(view, "decide")  # Exercise the worker boundary locally.
        return decide(view)

    groups = {}
    pairs = []
    for number, row in enumerate(rows, 1):
        require(set(row) == {"comparison_id", "giver", "split", "first", "second"}
                and row["split"] == "development", "Unexpected mapping fields or split")
        giver = row["giver"]
        group = groups.setdefault(row["comparison_id"], {})
        require(giver in GIVERS and giver not in group, "Invalid or duplicate giver")
        keys = row["first"], row["second"]
        group[giver] = keys
        first, second = (tasks[key] for key in keys)
        require(all(t["giver"] == giver and t["receiver"] == "mtg_human"
                    for t in (first, second)), "Mapping direction mismatch")
        left, right = (Episode(reader, Case(t, t)) for t in (first, second))
        support = left.support()
        require(support == right.support(), "M1 support changed within a pair")
        # Finish every scripted selection before serializing either query.
        for result in play(support, seed=11, policy=policy).values():
            checkpoints(result)
        pairs.append(Pair(number, "animal-human", direction(first), left, right, keys))

    for cid, group in groups.items():
        require(group.keys() == set(GIVERS), "Missing giver in comparison")
        require(cid == digest(["m1-cortex-development", *(group[g] for g in GIVERS)]),
                "Changed comparison or request order")

    predictions = {}
    for pair in pairs:
        # Identical B rows serve as a negative control. No reference enters a prediction.
        prediction = pair.left.support()["B"][:8]
        for key, episode in zip(pair.keys, (pair.left, pair.right), strict=True):
            packet = request_packet(episode)
            require(digest(packet) == key, "Core request does not match the full packet")
            require(key not in predictions, "Repeated request in the matched cortex roster")
            predictions[key] = {"prediction": prediction}

    if pairs:
        summary = score(reader, pairs, predictions)["summary"]
        require(summary["valid_inputs"] == len(predictions) and summary["solved"] == 0,
                "Identical B forecasts must be valid and solve zero cortex pairs")
    return len(predictions)


def verify(cortex, controls):
    """Compare organizer summaries with the frozen M1 replication targets."""
    human = controls["arms"]["human-human"]
    sampled = human["copy-c"]
    checks = [
        ("Source pairs", cortex["cortex_pairs_entering"], 57),
        ("Excluded for spare cells", cortex["pairs_excluded_for_spare_cells"], 0),
        ("Unmatched source pairs", cortex["unmatched_source_pairs"], 21),
        ("Donor-floor exclusions", cortex["comparisons_excluded_by_donor_floor"], 0),
        ("Cortex comparisons", cortex["retained_comparisons"], 18),
        ("Cortex pairs", cortex["retained_source_pairs"], 36),
        ("Cortex requests", cortex["distinct_requests"], 72),
        ("Validated handoff requests", cortex["handoff_requests"], 72),
        ("Preview pairs", controls["preview_pairs"], 59),
        ("Sampling repetitions", controls["repetitions_for_sampled_controls"], 100),
        ("First-eight C, passed/assigned",
         f'{controls["first_eight_human_passes"]}/{human["first-eight-c"]["pairs"]}', "19/23"),
        ("Sampled C, pair-weighted (%)", round(sampled["task_proportional_pass_pct"], 2), 81.35),
        ("Sampled C, balanced (%)", round(sampled["balanced_pass_pct"], 2), 84.63),
        ("Mixed, pair-weighted (%)",
         round(controls["mixed"]["task_proportional_pass_pct"], 2), 42.44),
        ("Real beats independent B and exchanged real in every arm", controls["arm_checks_passed"], True),
    ]
    for method, expected in (("independent-b", 16.86), ("real", 96.78)):
        groups = [arm[method] for arm in controls["arms"].values()]
        count = sum(g["pairs"] for g in groups)
        total = sum(g["pairs"] * g["task_proportional_pass_pct"] for g in groups)
        checks.append((f"{method} pairs", count, 59))
        checks.append((f"{method}, pair-weighted (%)", round(total / count, 2) if count else None, expected))

    print("Check | Observed | Expected | Status")
    failed = []
    for label, observed, expected in checks:
        match = observed == expected
        print(f"{label} | {observed} | {expected} | {'MATCH' if match else 'REVIEW'}")
        if not match:
            failed.append(label)
    if failed:
        raise SystemExit("Review M1 differences before proceeding: " + ", ".join(failed))
