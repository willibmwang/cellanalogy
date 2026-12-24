"""Organizer-only matched receiver index for a development sensitivity analysis."""

from collections import defaultdict
from .episodes import MIN_DONORS


def index(reader):
    """Pin one A/C per template. Use one B/D per eligible human receiver donor."""
    obs = reader.data.obs
    donors = obs.donor.tolist()
    species = obs.species.tolist()
    templates = defaultdict(dict)
    for t in reader.tasks():
        if t["track"] == "species" and species[t["B"][0]] == "Human":
            key = t["giver"], t["receiver"], tuple(t["anchors"]), t["target"]
            templates[key].setdefault(donors[t["B"][0]], t)
    for i, group in enumerate(templates.values(), 1):
        members = list(group.values())
        if len(members) < MIN_DONORS:
            raise ValueError("Insufficient receivers for a donor comparison")
        # The next row cyclically provides a different B. Every B gets used once in each arm.
        for current, other in zip(members, members[1:] + members[:1]):
            yield dict(
                comparison=i,
                giver=current["giver"],
                receiver=current["receiver"],
                fixed_ac_and_panel=members[0]["id"],
                matched_bd=current["id"],
                swapped_b=other["id"],
            )


def cases(reader, features=64):
    """Yield organizer key, worker input and private reference for each matched receiver.

    Reuse the prediction for swapped_b as a negative control against the current
    reference. Neither the comparison index nor the reference goes to a worker.
    """
    tasks = {t["id"]: t for t in reader.tasks()}
    for row in index(reader):
        fixed = tasks[row["fixed_ac_and_panel"]]
        real = tasks[row["matched_bd"]]
        payload = reader.model_input(fixed, features)
        _, y, cols = reader.panel(fixed, 1, features)
        payload["B"] = y[real["B"]][:, cols].toarray().tolist()
        payload["id"] = "matched-" + row["matched_bd"]
        yield row, payload, y[real["D"]][:, cols].toarray()
