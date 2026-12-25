"""Reconstruct paired queries from existing alpha-003 blocks, without scoring hidden profiles."""

import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
from itertools import combinations, product
import json
from pathlib import Path

from alpha.coverage import donor_key
from alpha.episodes import MIN_DONORS, SEED
from alpha.export import Reader
from alpha.verify import require, verify
from evaluation.calibration import pools
from evaluation.gateway.adapter import matrix
from evaluation.protocol import Case, Episode, assignments, digest, direction, encode
from evaluation.rehearsal.target_audit import paired_sample
from evaluation.runner import frozen_prefix, snapshot
from evaluation.targets import eligible_pairs
from tools.audit_paired_plan import rotate, sufficient


@dataclass
class Menu:
    # Keys of left/right are exact anchor row blocks. Values point to the two source tasks.
    domain: str
    anchors: tuple
    targets: tuple
    left: dict
    right: dict
    assay: bool

    @property
    def size(self):
        return max(len(self.left), len(self.right))

    def pairs(self, counts):
        a, b = counts
        require(
            MIN_DONORS <= a <= len(self.left) and MIN_DONORS <= b <= len(self.right),
            "Insufficient donor support",
        )
        seed = (SEED, self.domain, self.anchors, self.targets)
        left = sorted(self.left, key=lambda k: digest([seed, "A", k]))[:a]
        right = left if self.assay else sorted(self.right, key=lambda k: digest([seed, "B", k]))[:b]
        require(len(right) == b, "Paired assay budgets must match")
        for i in range(max(a, b)):
            ac = self.left[left[i % a]]
            bd = self.right[right[i % b]]
            yield tuple(merge(x, y) for x, y in zip(ac, bd))


def merge(x, y):
    require(
        direction(x) == direction(y)
        and x["anchors"] == y["anchors"]
        and x["target"] == y["target"],
        "Changed transfer or cell types",
    )
    if x["track"] == "modality":
        require(x["A"] == y["B"], "Unpaired assay rows")
    t = dict(x, B=y["B"], D=y["D"])
    t.pop("id", None)
    return dict(t, id="joint-" + digest(t))


def menus(tasks, donors, spare=None):
    """Match giver blocks across two targets and receiver blocks across the same targets."""
    index = defaultdict(lambda: defaultdict(lambda: ({}, {})))
    for task in tasks:
        sides = index[direction(task), tuple(task["anchors"])][task["target"]]
        for side, role in enumerate("AB"):
            key = tuple(task[role])
            other = sides[side].setdefault(key, task)
            tail = "CD"[side]
            require(other[tail] == task[tail], "Ambiguous target for a block")

    for (domain, anchors), targets in index.items():
        for x, y in combinations(sorted(targets), 2):
            left, right = [
                {k: (first[k], second[k]) for k in first.keys() & second.keys()}
                for first, second in zip(targets[x], targets[y])
            ]
            if not left or not right:
                continue
            assay = next(iter(left.values()))[0]["track"] == "modality"
            if spare is not None:
                right = {
                    k: pair
                    for k, pair in right.items()
                    if all(len(spare[t["D"][0]]) >= 8 for t in pair)
                }
            if assay:
                common = left.keys() & right.keys()
                left = {k: left[k] for k in common}
                right = {k: right[k] for k in common}
            # The original template builder already selects one unit per donor.
            for side in (left, right):
                require(len({donors[k[0]] for k in side}) == len(side), "Repeated donor unit")
            if min(len(left), len(right)) >= MIN_DONORS:
                yield Menu(domain, anchors, (x, y), left, right, assay)


def inventory(tasks, donors, spare):
    """Compare the two matching orders with identical cell and donor requirements."""
    original = list(eligible_pairs(tasks, donors))
    table = []
    for strict in (False, True):
        values = defaultdict(lambda: defaultdict(list))
        for (domain, anchors, x, y), pairs in original:
            if strict:
                pairs = [p for p in pairs if all(len(spare[t["D"][0]]) >= 8 for t in p)]
            if sufficient(pairs, donors):
                values[domain]["original"].append(((x, y), len(pairs)))
        for m in menus(tasks, donors, spare if strict else None):
            values[m.domain]["reconstructed"].append((m.targets, m.size))
        for domain in sorted(values):
            for method in ("original", "reconstructed"):
                group = values[domain][method]
                table.append(
                    dict(
                        direction=domain,
                        spares_required=strict,
                        method=method,
                        target_pairs=len({pair for pair, n in group}),
                        target_labels=len({x for pair, n in group for x in pair}),
                        templates=len(group),
                        rotations=sum(n for pair, n in group),
                    )
                )
    return table


def contrasts(reader, tasks, donors, spare):
    """A label-level catalog. One row per direction and unordered target pair."""
    obs = reader.data.obs
    names = dict(zip(obs.cell_type, obs.label))
    groups = defaultdict(list)
    for item in menus(tasks, donors, spare):
        groups[item.domain, item.targets].append(item)
    old = set()
    for (d, _, x, y), pairs in eligible_pairs(tasks, donors):
        usable = [p for p in pairs if all(len(spare[t["D"][0]]) >= 8 for t in p)]
        if sufficient(usable, donors):
            old.add((d, (x, y)))
    require(old.issubset(groups), "A previously eligible contrast was lost")
    for (d, targets), items in sorted(groups.items()):
        example = max(items, key=lambda m: (min(len(m.left), len(m.right)), m.size, m.anchors))
        t = next(iter(example.right.values()))[0]
        yield dict(
            giver=reader.sources[t["giver"]]["species"],
            receiver=reader.sources[t["receiver"]]["species"],
            tissue=obs.tissue.iat[t["B"][0]],
            direction=d,
            first_target=names[targets[0]],
            second_target=names[targets[1]],
            new_comparison=(d, targets) not in old,
            templates=len(items),
            paired_rotations=sum(m.size for m in items),
            example_anchors=" / ".join(names[x] for x in example.anchors),
            example_giver_donors=len(example.left),
            example_receiver_donors=len(example.right),
        )


def choose(options):
    """Maximize distinct target labels, then distinct pairs, within one tissue."""
    routes = sorted(options)

    def score(pairs):
        return len(set().union(*pairs)), len(set(pairs)), digest([SEED, routes, pairs])

    selections = product(*(sorted(options[d]) for d in routes))
    best = max(selections, key=score)
    used = set()
    for d, targets in zip(routes, best):
        group = options[d][targets]
        item = max(group, key=lambda m: (len(set(m.anchors) - used), digest([SEED, d, m.anchors])))
        used.update(item.anchors)
        yield item


def selected(reader, tasks, donors, spare):
    # Fix the original proposal's per-direction donor counts before considering cell types.
    budgets = defaultdict(lambda: (set(), set()))
    for a, b in paired_sample(reader):
        if a["track"] == "modality" or reader.sources[a["receiver"]]["species"] == "Human":
            for i, role in enumerate("AB"):
                budgets[direction(a)][i].add(donors[a[role][0]])
    counts = {d: (len(x), len(y)) for d, (x, y) in budgets.items()}
    exclude = {
        (direction(c.matched), frozenset(c.matched["anchors"]))
        for c in assignments(tasks, reader, "pilot")
    }
    by_tissue = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for item in menus(tasks, donors, spare):
        d = item.domain
        if d not in counts or (d, frozenset(item.anchors)) in exclude:
            continue
        if len(item.left) >= counts[d][0] and len(item.right) >= counts[d][1]:
            tissue = reader.data.obs.tissue.iat[next(iter(item.left))[0]]
            by_tissue[tissue][d][item.targets].append(item)
    require(set(counts) == {d for group in by_tissue.values() for d in group}, "Missing direction")
    reciprocal = defaultdict(set)
    by_context = {}
    for t in tasks:
        key = (t["giver"], t["receiver"], tuple(t["anchors"]), tuple(t["C"]))
        require(by_context.setdefault(key, t["A"]) == t["A"], "Ambiguous reciprocal A")
        reciprocal[t["giver"], t["receiver"], tuple(t["A"]), t["target"]].add(tuple(t["C"]))
    for tissue in sorted(by_tissue):
        for item in choose(by_tissue[tissue]):
            pairs = list(item.pairs(counts[item.domain]))
            require(sufficient(pairs, donors), "Insufficient joint donors")
            for pair in pairs:
                yield "cross-assay" if item.assay else "animal-human", item.domain, pair
            if item.assay:
                continue
            # Identical B/D and panel, replacing only the animal A/C by a second human's.
            alternate = rotate(pairs, reciprocal, donors)
            for pair in pairs:
                contexts = alternate.pop(tuple(pair[0]["B"]), None)
                if contexts is None:
                    continue
                human = []
                for t, c in zip(pair, contexts):
                    a = by_context[t["receiver"], t["giver"], item.anchors, tuple(c)]
                    new = dict(t, track="donor", giver=t["receiver"], A=a, C=c)
                    new.pop("id")
                    human.append(dict(new, id="donor-" + digest(new)))
                yield "human-human", item.domain, tuple(human)


class AlignedHumanEpisode(Episode):
    """Aligned RNA controls always use the same B-selected panel on both sides."""

    def panel(self, reader, side, visibility):
        return super().panel(reader, 1, visibility)


def packets(reader, plan, tasks, donors, spare):
    verify(reader.data, [t for arm, _, pair in plan if arm != "human-human" for t in pair])
    visible = {(tuple(t["A"]), tuple(t["C"])) for t in tasks}
    matched = {(tuple(t["B"]), tuple(t["D"])) for t in tasks}
    used = {digest(Episode(reader, c).support()) for c in assignments(tasks, reader, "pilot")}
    obs = reader.data.obs
    labels = dict(zip(obs.cell_type, obs.label))
    aliases = {key: f"D{i:03}" for i, key in enumerate(sorted(set(donors)), 1)}
    groups = defaultdict(list)
    rows, ledger, requests = [], [], {}
    for number, (arm, domain, pair) in enumerate(plan, 1):
        a, b = pair
        groups[arm, domain].append(pair)
        require(
            a["target"] != b["target"] and a["A"] == b["A"] and a["B"] == b["B"], "Invalid pair"
        )
        if arm == "human-human":
            require(donors[a["A"][0]] != donors[a["B"][0]], "Human donor reused")
        klass = AlignedHumanEpisode if arm == "human-human" else Episode
        episodes = [klass(reader, Case(t, t)) for t in pair]
        one, two = [digest(ep.support()) for ep in episodes]
        require(one == two and one not in used, "Different or repeated support packet")
        used.add(one)
        for t, ep in zip(pair, episodes):
            require(
                (tuple(t["A"]), tuple(t["C"])) in visible
                and (tuple(t["B"]), tuple(t["D"])) in matched,
                "Role changed",
            )
            require(len(spare[t["D"][0]]) >= 8, "Missing calibration cells")
            # Offline preview format. The paired launcher independently binds the wire messages.
            packet = dict(**frozen_prefix(ep.support()), query={"C": ep.query()["C"]})
            for role in ("A", "B"):
                matrix(packet["support"][role], 32)
            matrix(packet["query"]["C"], 16)
            code = digest(packet)
            require(code not in requests, "Repeated generation input")
            requests[code] = packet
            ledger.append(dict(pair=number, arm=arm, direction=domain, request_sha256=code, task=t))
        rows.append(
            dict(
                pair=number,
                arm=arm,
                matched_direction=domain,
                tissue=episodes[0].tissue,
                giver_source=a["giver"],
                receiver_source=a["receiver"],
                giver_donor=aliases[donors[a["A"][0]]],
                receiver_donor=aliases[donors[a["B"][0]]],
                **{f"anchor_{j}": labels[x] for j, x in enumerate(a["anchors"], 1)},
                first_target=labels[a["target"]],
                second_target=labels[b["target"]],
            )
        )
    require(all(sufficient(p, donors) for p in groups.values()), "Donor quota failed")
    require(len(rows) == 59 and len(requests) == 118, "Unexpected preview size")
    return rows, ledger, [requests[k] for k in sorted(requests)]


def catalog(reader, output):
    manifest = Path(__file__).resolve().parents[1] / "alpha/releases/alpha-003.json"
    require(
        snapshot(reader)["manifest_sha256"] == digest(json.loads(manifest.read_bytes())),
        "Expected the alpha-003 development release",
    )
    tasks = list(reader.tasks())
    obs = reader.data.obs
    donors = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    spare = pools(reader, tasks)
    capacity = inventory(tasks, donors, spare)
    label_rows = list(contrasts(reader, tasks, donors, spare))
    plan = list(selected(reader, tasks, donors, spare))
    rows, ledger, requests = packets(reader, plan, tasks, donors, spare)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    for filename, data in [
        ("pairs.csv", rows),
        ("capacity.csv", capacity),
        ("contrasts.csv", label_rows),
    ]:
        with (output / filename).open("x", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    for filename, data in [("organizer.jsonl", ledger), ("preview.jsonl", requests)]:
        with (output / filename).open("xb") as f:
            for row in data:
                f.write(encode(row) + b"\n")
    print(
        len(rows),
        "pairs,",
        len(requests),
        "offline inputs,",
        len({t["target"] for _, _, p in plan for t in p}),
        "distinct target labels",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="New private preview directory under runs/")
    args = cli.parse_args()
    catalog(Reader(), args.output)
