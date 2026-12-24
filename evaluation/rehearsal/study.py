"""Collect choices using A/B only. Evaluate developmental counterfactuals in a later pass."""

from collections import defaultdict
import gzip
from itertools import zip_longest
import json
from pathlib import Path

import numpy as np
import pandas as pd

from alpha.build import checksum
from alpha.coverage import donor_key
from alpha.episodes import SEED
from alpha.export import Reader
from ..metrics import energy
from ..protocol import Case, Episode, digest, direction, encode
from ..runner import snapshot, call, source_hashes, AdapterError
from ..worker import predict
from .environment import BUDGETS, Lab, blocks, fit, draw, decision


def sample(reader, per_direction):
    tables = defaultdict(dict)
    for t in reader.tasks():
        name = direction(t)
        key = digest([SEED, name, t["anchors"], t["target"]])
        tables[name].setdefault(key, []).append(t)
    for name, template in sorted(tables.items()):
        for key in sorted(template)[:per_direction]:
            for t in template[key]:
                yield Case(t, t)


def play(support, budget, seed, feedback=True, policy=decision):
    lab = Lab(support, budget, seed, feedback)
    for _ in range(budget + 1):
        reply = lab.step(policy(lab.observe()))
        if lab.choice is not None:
            return dict(history=lab.history, **reply)
    raise ValueError("No commitment within budget")


def collect(
    path, per_direction=8, seed=SEED, adapter=None, timeout=60, budget=8, feedback=True, root=None
):
    reader = Reader(root) if root else Reader()
    if not (1 <= per_direction <= 512 and budget in BUDGETS and timeout > 0):
        raise ValueError("Check the sample, budget and timeout")
    metadata = dict(
        **snapshot(reader),
        seed=seed,
        per_direction=per_direction,
        budget=budget,
        code={
            **source_hashes(),
            **{"rehearsal/" + p.name: checksum(p) for p in Path(__file__).parent.glob("*.py")},
        },
        feedback=feedback,
        policy=digest(adapter) if adapter else "scripted",
    )
    path.mkdir(mode=0o700, parents=True)
    trace = path / "choices.jsonl.gz"
    outcome_count = 0

    def adapter_policy(view):
        return call(adapter, "decide", view, timeout)

    with gzip.open(trace, "xt", compresslevel=1) as f:
        for case in sample(reader, per_direction):
            support = Episode(reader, case).support()
            record = dict(task=case.matched["id"], support_sha256=digest(support))
            try:
                record.update(
                    play(support, budget, seed, feedback, adapter_policy if adapter else decision)
                )
            except (AdapterError, ValueError) as exc:
                if not adapter:
                    raise
                record["error"] = str(exc)
            f.write(encode(record).decode() + "\n")
            outcome_count += 1
    metadata.update(episodes=outcome_count, choices_sha256=checksum(trace))
    (path / "rehearsal.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Committed {outcome_count} A/B-only episodes.", flush=True)


def loss_by_action(support, query, ref, actions, seed):
    """Common draws for candidate and counterfactual, distinct from rehearsal randomness."""
    state = fit(blocks(support))
    seeds = range(seed + 10000, seed + 10005)
    losses = {a: np.mean([energy(draw(state, a, query, s), ref) for s in seeds]) for a in actions}
    copy = np.mean([energy(predict(support, "resample-b", s), ref) for s in seeds])
    return losses, copy


def gain(base, candidate):
    return float((base - candidate) / (base + candidate + 1e-12))


def diagnostic(history, losses, copy_loss):
    """Private replay of the scripted policy. No hidden-target best-of-k selection."""
    start = history[0]
    first = losses[start["probe"]]
    for k in BUDGETS:
        if k > len(history):
            break
        trials = history[:k]
        picked = min(trials, key=lambda r: r["loss"])
        score = losses[picked["probe"]]
        # Expected loss of uniform choice among the identical k candidates without scores.
        uniform = float(np.mean([losses[p["probe"]] for p in trials]))
        yield dict(
            probes=k,
            choice=picked["probe"],
            rehearsal_gain=gain(start["loss"], picked["loss"]),
            hidden_gain=gain(first, score),
            vs_uniform=gain(uniform, score),
            vs_copy=gain(copy_loss, score),
            improved=float(first - score > 1e-12),
            worsened=float(score - first > 1e-12),
            changed=float(picked != start),
            hidden_loss=score,
            fixed_loss=first,
            uniform_loss=uniform,
            copy_loss=copy_loss,
        )


def summarize(frame):
    ids = ["probes", "direction", "donor", "target"]
    within = frame.groupby(ids).mean(numeric_only=True)
    donors = within.groupby(level=ids[:-1]).mean()
    directions = donors.groupby(level=ids[:2]).mean()
    sizes = frame.groupby(ids[:2]).agg(episodes=("task", "size"), donors=("donor", "nunique"))
    report = sizes.join(directions)
    cols = ["rehearsal_gain", "hidden_gain", "vs_uniform", "vs_copy", "changed", "improved", "worsened"]
    macro = directions[[c for c in cols if c in directions]].groupby(level="probes").mean()
    return report.reset_index(), macro.reset_index()


def score(path, root=None):
    cfg = json.loads((path / "rehearsal.json").read_text())
    reader = Reader(root) if root else Reader()
    log = path / "choices.jsonl.gz"
    if (
        snapshot(reader)["manifest_sha256"] != cfg["manifest_sha256"]
        or checksum(log) != cfg["choices_sha256"]
    ):
        raise ValueError("Release or committed choices changed")
    obs = reader.data.obs
    keys = [donor_key(s, d) for s, d in zip(obs.source, obs.donor)]
    codes = {k: i for i, k in enumerate(sorted(set(keys)))}
    records = []
    with gzip.open(log, "rt") as stream:
        for case, line in zip_longest(sample(reader, cfg["per_direction"]), stream):
            if case is None or not line:
                raise ValueError("Episode count mismatch")
            ep = Episode(reader, case)
            t = case.matched
            support = ep.support()
            r = json.loads(line)
            if t["id"] != r["task"] or digest(support) != r["support_sha256"]:
                raise ValueError("Episode or support changed")
            if "error" in r:
                raise ValueError(
                    "Incomplete adapter study. Inspect failed episodes before reporting gains."
                )
            history = r["history"]
            actions = [p["probe"] for p in history]
            if (
                digest(history) != r["trace_sha256"]
                or r["committed"] not in actions
                or len(actions) > cfg["budget"]
                or len(actions) != len(set(actions))
            ):
                raise ValueError("Invalid trace")
            curves = cfg["policy"] == "scripted" and cfg["feedback"]
            if curves and min(history, key=lambda p: p["loss"])["probe"] != r["committed"]:
                raise ValueError("Inconsistent scripted choice")
            # External policies are graded on their actual commitment, never a post-hoc winner.
            losses, copy = loss_by_action(support, ep.query()["C"], ep.reference(), actions, cfg["seed"])
            if curves:
                values = diagnostic(history, losses, copy)
            else:
                final = losses[r["committed"]]
                values = [
                    dict(
                        probes=cfg["budget"],
                        choice=r["committed"],
                        hidden_loss=final,
                        hidden_gain=gain(losses[actions[0]], final),
                        vs_copy=gain(copy, final),
                        vs_uniform=gain(np.mean(list(losses.values())), final),
                        changed=float(actions[0] != r["committed"]),
                        improved=float(final < losses[actions[0]] - 1e-12),
                        worsened=float(final > losses[actions[0]] + 1e-12),
                    )
                ]
            for entry in values:
                records.append(
                    dict(
                        task=t["id"],
                        direction=direction(t),
                        target=t["target"],
                        donor=codes[keys[t["D"][0]]],
                        **entry,
                    )
                )
    frame = pd.DataFrame(records)
    if frame.task.nunique() != cfg["episodes"]:
        raise ValueError("Wrong number of graded episodes")
    directions, macro = summarize(frame)
    frame.to_csv(path / "private.csv.gz", index=False)
    directions.to_csv(path / "directions.csv", index=False, float_format="%.9g")
    macro.to_csv(path / "curve.csv", index=False, float_format="%.9g")
    print(macro.to_string(index=False))
    return frame
