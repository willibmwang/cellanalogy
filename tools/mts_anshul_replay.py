"""Offline A1 demo. Only invented anchors, predictions and references enter this program."""

import argparse
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pandas as pd
from scipy.sparse import csr_matrix

from evaluation.paired import Pair
from evaluation.paired_report import scorecard
from evaluation.paired_score import score
from evaluation.protocol import digest
from evaluation.rehearsal.environment import blocks, draw, fit
from evaluation.rehearsal.practice import CONDITIONS, checkpoints, play

SCRIPT = (
    {"probe": "marginal/all"},
    {"probe": "marginal/nearest", "incumbent": "marginal/all"},
    {"probe": "cell-poisson/all", "incumbent": "marginal/nearest"},
    {"probe": "cell-poisson/nearest", "incumbent": "marginal/nearest"},
    {"commit": "marginal/nearest"},
)
BUCKETS = ("neither", "one", "wrong_or_tie", "lost_to_b", "passed")


def join(pairs, responses):
    """Join before converting to a dict, so conflicting duplicates cannot disappear."""
    allowed = {key for pair in pairs for key in pair.keys}
    answers = {}
    for key, answer in responses:
        if key not in allowed or (key in answers and digest(answers[key]) != digest(answer)):
            raise ValueError("Unknown or conflicting response")
        answers[key] = answer
    return answers


def waterfall(rows):
    counts = dict.fromkeys(BUCKETS, 0)
    errors = Counter()
    for row in rows:
        x, y = row["targets"]
        valid = int(x["valid"]) + int(y["valid"])
        if row["valid"] != (valid == 2):
            raise ValueError("Pair validity disagrees with target flags")
        errors.update(t["status"] for t in (x, y) if not t["valid"])
        if valid < 2:
            bucket = BUCKETS[valid]
        elif not row["match"]:
            bucket = "wrong_or_tie"
        elif not (x["beats_b"] and y["beats_b"]):
            bucket = "lost_to_b"
        else:
            bucket = "passed"
        if bool(row["passed"]) != (bucket == "passed"):
            raise ValueError("Inconsistent pair verdict")
        counts[bucket] += 1
    return counts, errors


def anchors():
    sizes = [11, 11, 10]
    labels = [i for i, size in enumerate(sizes) for _ in range(size)]
    return dict(A=[[i, 1] for i in labels], B=[[i, 4] for i in labels],
                anchor_block_sizes=sizes, output_shape=[8, 2])


def record(seed, actions=None):
    """Rebuild all three labs. The policy gets no query or reference."""
    support = anchors()
    observations = {mode: [] for mode in CONDITIONS}

    def policy(view):
        mode = view["feedback"]
        trials = view["trials"]
        if mode == "blind" and any(set(t) - {"probe", "incumbent"} for t in trials):
            raise ValueError("Feedback leaked into blind view")
        observations[mode].append(digest(view))
        sequence = SCRIPT if actions is None else actions[mode]
        return sequence[len(trials)].copy()

    runs = play(support, seed, policy)
    for mode, run in runs.items():
        run["observations"] = observations[mode]
        run["commit_lock"] = digest(run["committed"])
    return dict(seed=seed, support=digest(support), runs=runs)


def verify(trace):
    """Replay logged actions, never logged feedback, against the fixed A1 script."""
    actions = {}
    for mode in CONDITIONS:
        run = trace["runs"][mode]
        checkpoints(run)  # Includes the production history hash check.
        steps = [{k: v for k, v in t.items() if k in ("probe", "incumbent")}
                 for t in run["history"]]
        steps.append({"commit": run["committed"]})
        if run["commit_lock"] != digest(run["committed"]) or tuple(steps) != SCRIPT:
            raise ValueError("Changed action or commitment")
        actions[mode] = steps
    replay = record(trace["seed"], actions)
    if digest(replay) != digest(trace):
        raise ValueError("Replay disagrees with recorded observations or feedback")
    return digest(replay)


def examples(n, support=None, value=1):
    """Tiny paired-score reader with eight spare rows per invented target."""
    support = support or dict(A=[[0]*64]*32, B=[[0]*64]*32,
                              anchor_block_sizes=[11, 11, 10], output_shape=[8, 64])
    obs = pd.DataFrame(dict(source="toy", donor="one", unit="batch",
                            cell_type=["anchor"]*32 + ["X"]*16 + ["Y"]*16,
                            partition=["context"]*32 + (["reference"]*8 + ["context"]*8)*2))
    data = csr_matrix(support["B"] + [[value]*64]*16 + [[value+1]*64]*16)

    def episode(label, start):
        task = dict(A=list(range(32)), B=list(range(32)), C=[],
                    D=list(range(start, start+8)), target=label)
        return SimpleNamespace(case=SimpleNamespace(matched=task), y=data,
                               dest_cols=list(range(64)), support=lambda: support,
                               reference=lambda: data[start:start+8].toarray())

    x, y = episode("X", 32), episode("Y", 48)
    reader = SimpleNamespace(data=SimpleNamespace(obs=obs),
                             tasks=lambda: [x.case.matched, y.case.matched])
    pairs = [Pair(i, "animal-human", f"toy-{i//10}", x, y,
                  (digest([i, "X"]), digest([i, "Y"]))) for i in range(n)]
    answers = {key: {"prediction": ep.reference().tolist()}
               for pair in pairs for key, ep in zip(pair.keys, (x, y))}
    return reader, pairs, answers


def five_cases():
    reader, pairs, answers = examples(5)
    for key in pairs[0].keys:
        del answers[key]
    answers[pairs[1].keys[0]] = {"error": "refusal"}
    x, y = pairs[2].keys
    answers[y] = answers[x]
    answers[pairs[3].keys[0]] = {"prediction": [[0]*64]*8}
    return score(reader, pairs, join(pairs, answers.items()))


def evaluate(trace, query, reference):
    """Only open synthetic C and D after replay succeeds."""
    lock = verify(trace)
    support = anchors()
    rule = trace["runs"]["distribution"]["committed"]
    state = fit(blocks(support))
    predictions = [draw(state, rule, q, trace["seed"]).tolist() for q in query()]
    wide = {**support, "output_shape": [8, 64]}
    for key in ("A", "B"):
        wide[key] = [row * 32 for row in support[key]]
    reader, pairs, _ = examples(1, wide, reference())
    answers = {key: {"prediction": [row * 32 for row in pred]}
               for key, pred in zip(pairs[0].keys, predictions, strict=True)}
    return lock, score(reader, pairs, answers)["rows"][0]


def demo(seed):
    trace = record(seed)
    run = trace["runs"]["distribution"]
    lines = [f"Seed {seed}, distribution"]
    for i, trial in enumerate(run["history"], 1):
        lines.append(f"{i} probe {trial['probe']} MMD²={trial['mmd2']:.6f}")
    lines.append("5 commit " + run["committed"])
    lines.append("Checkpoints " + ", ".join(f"{k}={v}" for k, v in checkpoints(run).items()))
    lines.append("Original " + digest(trace))
    for c, d in ((0, 1), (1, 1), (1, 4)):
        lock, _ = evaluate(record(seed), lambda: [[[i, 1]] * 16 for i in (c, c + 1)],
                           lambda: d)
        if lock != digest(trace):
            raise ValueError("C/D changed pre-query decisions")
    lines.extend(["Replay   " + lock, "Changed C/D: unchanged decisions. Blind scores hidden."])
    for key, replacement in (("probe", "poisson/all"), ("mmd2", -1)):
        changed = deepcopy(trace)
        changed["runs"]["distribution"]["history"][0][key] = replacement
        try:
            verify(changed)
        except ValueError:
            lines.append(f"Rejected altered {key}")
        else:
            raise ValueError("Tampered trace accepted")
    result = five_cases()
    counts, errors = waterfall(result["rows"])
    overall = scorecard([{"toy": result}])["models"]["toy"]["overall"]
    lines.append(f"Buckets {counts}, request errors {dict(errors)}")
    lines.append(f"Passed {overall['solved']}/{overall['pair_attempts']} including missing answers")
    reader, pairs, answers = examples(1)
    del answers[pairs[0].keys[0]]
    missing = score(reader, pairs, answers)
    after = scorecard([{"toy": missing}])["models"]["toy"]["overall"]
    if (after["solved"], after["pair_attempts"], after["valid_generations"]) != (0, 1, 1):
        raise ValueError("Missing answer accounting changed")
    lines.append("Remove one answer: 0/1 passed, 1/2 valid requests")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", required=True, action="store_true")
    parser.add_argument("--seed", type=int, default=11)
    print(demo(parser.parse_args().seed))
