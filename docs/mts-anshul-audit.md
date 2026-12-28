# A1 · Scoring and replay audit

**Anshul’s results** — All 10 A1 tests passed on synthetic data. The private pilot counts still need organizer verification. The original grader, weights, task list and results are unchanged.

## Minjun’s five-minute review

You can complete this review offline with the code in this PR.

### 1. Score one pair by hand

Write down your verdict before opening the answer. X should match D₁ and Y should match D₂. Each number is an MMD² error. **Lower is better.**

| Prediction | Error against D₁ | Error against D₂ |
|---|---:|---:|
| X | 0.10 | 0.60 |
| Y | 0.50 | 0.20 |
| Baseline (same eight cells sampled from B) | 0.30 | 0.15 |

- Is the average error lower for the intended matches than for the swapped matches?
- Does X beat the baseline on D₁?
- Does Y beat the baseline on D₂?

Both predictions are valid. All three improvements must exceed `1e-12` for the pair to pass.

<details>
<summary>Reveal Anshul’s verdict after you’ve made yours</summary>

**Fail.** The intended matches average 0.15 and the swapped matches average 0.55, so matching improves by 0.40. X beats the baseline by 0.20. Y loses by 0.05 because its error is 0.20 and the baseline’s is 0.15.

Change only the baseline’s D₂ error to 0.30 and the pair passes. A tie earns 0.5 in the assignment diagnostic but fails the strict matching check.

</details>

### 2. Run the tests and demo

From the repository root, activate the project environment if needed with `source .venv/bin/activate`. Use Python 3.11–3.13 with the [scientific dependencies](../alpha/requirements.txt) installed. Anshul used Python 3.13.5.

```sh
python -m unittest discover -s tests -p 'test_mts_anshul_replay.py' -v
python -m tools.mts_anshul_replay --synthetic --seed 11
```

### 3. Compare your output with this checklist

| Check | What you should see |
|---|---|
| Tests | 10 passed, 0 failed, 0 skipped |
| Decisions | Four probes, then `5 commit marginal/nearest` |
| Preferred rule after 1, 2 and 4 probes | `1=marginal/all, 2=marginal/nearest, 4=marginal/nearest` |
| Replay | The full `Original` and `Replay` fingerprints match each other |
| Hidden data | Changing C or D leaves earlier decisions unchanged. Blind trials show no scores. |
| Tampering | Both `Rejected altered probe` and `Rejected altered mmd2` appear. Rejection means the check worked. |
| Five synthetic pairs | Each outcome count is 1. One pair passes out of five. |
| Remove one answer from a separate passing pair | `0/1 passed, 1/2 valid requests`. The pair still counts. |

**Leave a PR comment** with your verdict, the two commands and whether the results matched. If anything differs, include the expected and observed synthetic output. Mark skipped checks as pending. Keep private records out of the PR.

## What the demo checks

The script tries four prediction rules on the known examples (A and B). It locks in a choice before opening the new inputs (C) or hidden answers (D). A checkpoint records the preferred rule so far. The dash means we didn’t request a checkpoint after probe 3.

| Probe | Rule | Practice MMD² | Checkpoint choice |
|---|---|---:|---|
| 1 | marginal/all | 0.781867 | marginal/all |
| 2 | marginal/nearest | 0.614459 | marginal/nearest |
| 3 | cell-poisson/all | 0.569853 | — |
| 4 | cell-poisson/nearest | 0.436924 | marginal/nearest |

Probe 4 has the lowest practice error. The script still chooses `marginal/nearest` because A1 specifies the decisions in advance. The starter demo uses a different policy and can choose differently.

Replay starts fresh and repeats the recorded actions in each feedback condition. It recomputes feedback and compares the full record, including what the selector saw. The final choice has its own check because the history fingerprint covers only the probes. The tests even alter feedback and recompute the history fingerprint. Replay still rejects the change before reading C or D.

The demo uses two features for practice and repeats them to make the 64 columns the scorer expects. It tests reproducibility. Whether feedback improves predictions is a separate experiment.

## How we checked the grader

The [A1 tests](../tests/test_mts_anshul_replay.py) calculate all six errors from the example’s table layout independently using plain Python loops. They apply `log1p`, take the median positive distance between B rows (fallback 1), and average Gaussian similarities at half, one and twice that scale. Within-population averages include self-comparisons. Both targets use the same seeded eight-cell sample from B.

The tests compare those results with the production scorer and check the scorecard’s primary rate, `100 × passes / assigned attempts`. The historical 50/25/25 weighted score and the share of individual losses within 10% of mean real-redraw loss are separate measures.

## How we counted failed pairs

Read the table from top to bottom. Count each pair in the **first** row it qualifies for. The synthetic column shows our test results. The pilot column contains the team’s published counts, pending a check against private records.

| Outcome | Synthetic pairs | Published pilot pairs |
|---|---:|---:|
| Neither prediction valid | 1 | 577 |
| Exactly one valid | 1 | 226 |
| Both valid, but swapped is better or tied | 1 | 31 |
| Correct match, but at least one prediction fails to beat B | 1 | 113 |
| Passed every check | 1 | 56 |
| **All assigned pairs** | **5** | **1,003** |

Each pair contains two requests. In the synthetic test, 7 of 10 requests were valid. Two answers were missing and one was a refusal. These request errors are counted separately.

The published pilot covers one trial of 17 Modal models × 59 pairs. It excludes the two native API models and service checks. The totals add up as follows.

- **200 complete pairs** = 31 + 113 + 56. Only these pairs can be checked for matching.
- **169 correct matches** = 113 + 56.
- **626 valid requests** = 226 + 2 × 200, out of 2,006 requests.
- **56 passes** out of all 1,003 assigned pairs.

<details>
<summary>Optional for reviewers · Full test commands and results</summary>

Run these in the same environment as step 2. The A1 tests and demo commands are above.

```sh
python3 -m tools.mts_start anshul
python -m tools.mts_start anshul --full
python -m unittest discover -s tests -p 'test_paired_score.py' -v
python -m unittest discover -s tests -p 'test_paired_report.py' -v
python -m unittest discover -s tests -p 'test_rehearsal_v2.py' -v
python -m unittest discover -s tests -p 'test_mts_handoff.py' -v
```

| Check | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Basic starter | 19 | 0 | 0 |
| Full starter | 81 | 0 | 0 |
| Paired score | 9 | 0 | 0 |
| Paired report | 4 | 0 | 0 |
| Rehearsal v2 | 10 | 0 | 0 |
| Synthetic handoff | 3 | 0 | 0 |
| New A1 tests | 10 | 0 | 0 |

Suites overlap. Both starters reported 10,556 pairs, 21,112 slots and 15,804 distinct
requests. No scoring discrepancy found in the tested cases.

</details>

<details>
<summary>Pending · Minjun and organizer only · Verify the private pilot totals</summary>

Skip this section during the five-minute review. Use only the organizer host, outside coding-agent sessions.

1. Verify the original file checksums and locks using the [Modal grading code](../evaluation/gateway/modal_grade.py). Stop if any record is missing or a checksum differs.
2. Set `VERIFIED_SCORES` to the verified trial’s `scores.json` path. From the repository root, run the block below. It checks for 17 models and the same 59 distinct pairs per model.
3. Compare the five counts with the published column above. Report only the aggregate counts, request error totals and any discrepancy. Keep the check pending until verified.

```sh
python - "$VERIFIED_SCORES" <<'PY'
import json, sys
from collections import Counter
from tools.mts_anshul_replay import waterfall
with open(sys.argv[1]) as source:
    models = json.load(source)["models"]
if len(models) != 17:
    raise ValueError("Wrong model count")
counts, errors = Counter(), Counter()
roster = None
for model in models.values():
    rows = model["rows"]
    ids = {row["pair"] for row in rows}
    if len(rows) != 59 or len(ids) != 59 or (roster is not None and ids != roster):
        raise ValueError("Incorrect or inconsistent pair roster")
    roster = ids
    buckets, codes = waterfall(rows)
    counts.update(buckets)
    errors.update(codes)
print(dict(counts), dict(errors))
PY
```

</details>
