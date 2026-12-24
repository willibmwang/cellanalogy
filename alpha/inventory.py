"""Report actual donor support by source and type, without cell or donor IDs."""

from collections import Counter, defaultdict
import csv
from itertools import chain
from pathlib import Path

from .export import Reader
from .storage import version_of


def inventory(reader):
    obs = reader.data.obs
    donors = obs.donor.tolist()
    used = defaultdict(set)
    episodes = Counter()
    anchors = Counter()
    for task in reader.tasks():
        key = (task["receiver"], task["target"])
        used[key].add(donors[task["D"][0]])
        episodes[key] += 1
        for name in {task["receiver"], task["giver"]}:
            for label in task["anchors"]:
                anchors[name, label] += 1
    for key, group in obs.groupby(["source", "cell_type"], observed=True, sort=True):
        name, label = key
        yield dict(
            source=name,
            species=group.species.iloc[0],
            tissue=group.tissue.iloc[0],
            cell_type=label,
            label=group.label.iloc[0],
            cells=len(group),
            donors=group.donor.nunique(),
            receiver_target_donors=len(used[key]),
            receiver_target_episodes=episodes[key],
            anchor_episodes=anchors[key],
        )


if __name__ == "__main__":
    reader = Reader()
    path = Path(__file__).parent / "releases" / (version_of(reader.path) + "-types.csv")
    rows = inventory(reader)
    first = next(rows)
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=first, lineterminator="\n")
        writer.writeheader()
        writer.writerows(chain([first], rows))
