"""Trusted organizer. A worker receives only support() and, after commitment, query()."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import random

from alpha.donor_controls import index as donor_index
from alpha.episodes import QUOTAS, SEED


def encode(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def release_id(record):
    """Compare releases and seed folds without changing a run's recorded manifest hash."""
    value = record["manifest_sha256"]
    # Only the matrix filename changed in the CellAnalogy alpha-003 development manifest.
    # Retain the original fold IDs for this exact manifest. Any other edit is a new release.
    if value == "c29a43e135db8a1b7ea2320f4f647685f7289275c87b914f86bb0ef98a2054f0":
        return "e83b55531a375693eef932b751a7e2b26a44cc5ba31f8fa8218991cb442c3f79"
    return value


def direction(task):
    return " -> ".join(f"{task[role]}/{m}" for role, m in zip(("giver", "receiver"), task["modalities"]))


@dataclass(frozen=True)
class Case:
    fixed: dict  # A, C and feature selection
    matched: dict  # B and D
    swap: str | None = None
    group: int | None = None


def assignments(tasks, reader, suite):
    if suite == "donor":
        # Reuse the organizer's registered fixed-panel comparison. No D is loaded here.
        by_id = {t["id"]: t for t in tasks}
        for row in donor_index(reader):
            yield Case(
                by_id[row["fixed_ac_and_panel"]],
                by_id[row["matched_bd"]],
                row["swapped_b"],
                row["comparison"],
            )
    elif suite == "full":
        for t in tasks:
            yield Case(t, t)
    elif suite == "human":
        for t in tasks:
            if t["track"] == "species" and reader.sources[t["receiver"]]["species"] == "Human":
                yield Case(t, t)
    elif suite == "paired":
        from .targets import eligible_pairs

        ids = {
            t["id"]
            for _, pairs in eligible_pairs(tasks, reader.data.obs.donor.tolist())
            for pair in pairs
            for t in pair
        }
        for t in tasks:
            if t["id"] in ids:
                yield Case(t, t)
    elif suite.startswith(("test-", "dev-")):
        from .splits import partition

        phase, name = suite.split("-", 1)
        for t in partition(reader, tasks, name)[phase]:
            yield Case(t, t)
    elif suite in {"pilot", "balanced"}:
        # One complete template per direction, preserving all donor rotations.
        selected = defaultdict(dict)
        for t in tasks:
            key = digest([SEED, direction(t), t["anchors"], t["target"]])
            selected[direction(t)].setdefault(key, []).append(t)
        for name, groups in sorted(selected.items()):
            for key in sorted(groups)[: 1 if suite == "pilot" else 8]:
                for task in groups[key]:
                    yield Case(task, task)
    else:
        raise ValueError("Unknown suite")


class Episode:
    """One pair of panels selected from visible anchors. No overseer objects go to workers."""

    def __init__(self, reader, case, visibility="named", context="ab", c_cells=16):
        if visibility not in ("named", "masked") or context not in ("ab", "b"):
            raise ValueError("Invalid episode condition")
        if c_cells not in (1, 4, 8, 16):
            raise ValueError("Choose 1, 4, 8 or 16 query cells")
        self.case, self.c_cells, self.context = case, c_cells, context
        self.tissue = reader.data.obs.tissue.iat[case.fixed["A"][0]]
        self.source, self.x, self.cols = self.panel(reader, 0, visibility)
        self.dest, self.y, self.dest_cols = self.panel(reader, 1, visibility)

    def panel(self, reader, side, visibility):
        spec, matrix, cols = reader.panel(self.case.fixed, side, 64)
        if visibility == "masked":
            # Break detection-rank shortcuts. Preserve A/C and B/D column identities.
            perm = list(range(len(cols)))
            random.Random(digest([SEED, side, spec["feature_ids"]])).shuffle(perm)
            spec = dict(modality=spec["modality"], width=len(cols))
            cols = cols[perm]
        else:
            spec = {k: spec[k] for k in ("species", "assay", "modality", "feature_names", "feature_ids")}
        return spec, matrix, cols

    def support(self):
        a, b = self.case.fixed, self.case.matched
        payload = dict(
            instruction=(
                "Prepare a fixed transfer rule from these support data only. "
                "B contains three receiver anchor types in the stated block sizes. "
                "The later query C is a fourth type in the giver domain. "
                "Its receiver counterpart is absent. Columns are local to each domain. "
                "Return your inference state before seeing C. No external data or updates after commitment."
            ),
            track=a["track"],
            anchor_block_sizes=list(QUOTAS),
            giver=self.source,
            receiver=self.dest,
            output_shape=[8, len(self.dest_cols)],
            B=self.y[b["B"]][:, self.dest_cols].toarray().tolist(),
        )
        if "species" in self.source:
            payload["tissue"] = self.tissue
        if self.context == "ab":
            payload["A"] = self.x[a["A"]][:, self.cols].toarray().tolist()
            payload["paired_anchors"] = a["track"] == "modality"
            payload["instruction"] += (
                " A and B are measurements of the same cells in paired rows."
                if payload["paired_anchors"]
                else " A has matching anchor types in the same block order as B. Rows are unpaired."
            )
        return payload

    def query(self):
        return dict(
            instruction=(
                "Use the committed rule to predict eight new receiver profiles for the population "
                "in C. Return only an eight-row JSON array of nonnegative integer counts "
                "in receiver column order. Do not fit on C."
            ),
            C=self.x[self.case.fixed["C"][: self.c_cells]][:, self.cols].toarray().tolist(),
        )

    def reference(self):
        return self.y[self.case.matched["D"]][:, self.dest_cols].toarray()


def reserve_rows(reader, tasks):
    """One equal-size real comparison, never used by any original A/B/C/D."""
    used = {i for t in tasks for role in "ABCD" for i in t[role]}
    obs = reader.data.obs
    keys = list(zip(obs.source, obs.donor, obs.unit, obs.cell_type))
    unused = defaultdict(list)
    for i, (k, part) in enumerate(zip(keys, obs.partition)):
        if part == "context" and i not in used:
            unused[k].append(i)
    extra = {
        k: random.Random(digest([SEED, *k])).sample(rows, 8)
        for k, rows in unused.items()
        if len(rows) >= 8
    }
    return {t["D"][0]: extra.get(keys[t["D"][0]]) for t in tasks}
