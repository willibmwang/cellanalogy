# Anshul’s guide to evaluation and the agent environment

**Start with [A1](#a1) on `mts/anshul-replay`.** The December 29 PR and December 30 demo run offline on synthetic inputs. Follow the [shared handoff](../CONTRIBUTING.md#first-joint-check) with Minjun. A2 and A3 are follow-up PRs. A4 is an optional design review.

From a clean checkout, start with `python3 -m tools.mts_start anshul`. With the [alpha environment activated](../CONTRIBUTING.md#start-from-a-clean-checkout), run `python -m tools.mts_start anshul --full` for the existing two-feature demo. Run the focused checks below from the repository root. The commands under **Run now** use existing code. Files named `mts_anshul*` and commands under **After implementation** are proposed additions. Keep private records on the organizer host. Never give an agent credentials, private directories, provider access or the confirmation data.

[A1 · Score and replay](#a1) · [A2 · Reliability](#a2) · [A3 · Feedback](#a3) · [A4 · Future design](#a4)

For measured organizer checks, use the [alpha-003 ZIP and verification instructions](../CONTRIBUTING.md#alpha-003-organizer-access). Keep the archive, combined folder and private index outside all worker environments.

## A1

**Verify the score independently and replay a complete turn sequence. Due December 29.**

**Agent prompt for A1**

```text
Read docs/mts-anshul.md A1 and “First joint check” in CONTRIBUTING.md.
Work offline on mts/anshul-replay. Add tools/mts_anshul_replay.py,
tests/test_mts_anshul_replay.py
and docs/mts-anshul-audit.md with commands and aggregate evidence.
Build a test-only independent MMD² and pass oracle, a mutually exclusive failure
waterfall, and one scripted four-probe replay using synthetic inputs. Compare
with the production scorer and scorecard. Preserve the frozen grader, weights,
roster and old results. Run the A1 checks. Return the exact commands, test and
skip counts, synthetic output, and any discrepancies with a minimal reproducer.
Do not read private data, call a provider, push or open a PR.
```

**Run now**

```sh
python -m unittest discover -s tests -p 'test_paired_score.py' -v
python -m unittest discover -s tests -p 'test_paired_report.py' -v
python -m unittest discover -s tests -p 'test_rehearsal_v2.py' -v
```

Check that the scorer and rehearsal tests actually ran. If they were skipped, check the environment against [alpha requirements](../alpha/requirements.txt). Resolve skips before reporting success.

### Recompute one pair by hand

Start from the synthetic [paired fixture](../tests/test_paired_score.py) and add a nonconstant B example. Keep the oracle in tests. Use plain loops over rows to compute the expected distances independently of [mmd.py](../evaluation/mmd.py), [criteria](../tools/audit_paired_plan.py) and [the grader](../evaluation/paired_score.py).

1. Apply `log1p` to each count. Set σ to the median positive Euclidean distance between distinct B rows, falling back to 1 if all rows coincide. Reuse σ for every distance in the pair.
2. For each pair of transformed rows, average `exp(−distance² / (2 × bandwidth²))` over bandwidths 0.5σ, σ and 2σ. Compute empirical MMD² as mean within X plus mean within Y minus twice the cross mean. Include the diagonals. Check row-permutation invariance.
3. Use one eight-row draw without replacement from B for **both** references. Check the seed derivation in [worker.py](../evaluation/worker.py) with `alpha.episodes.SEED`. Prove that swapping C leaves that draw unchanged.
4. Let `xx, xy` be prediction 1 against D₁ and D₂, `yx, yy` prediction 2 against D₁ and D₂, and `bx, by` the B losses. Both predictions must be valid. Require **all three** gains below to exceed `1e-12`.

```text
assignment gain = (xy + yx - xx - yy) / 2
target 1 gain   = bx - xx
target 2 gain   = by - yy
```

For example, `(xx,xy,yx,yy) = (0.10,0.60,0.50,0.20)` and `(bx,by) = (0.30,0.15)` give gains `0.40, 0.20, −0.05`. The targets match but the pair fails on target 2.

| Regression case | Expected result |
|---|---|
| Predictions equal distinct references, both beat B | Pass. Exchange predictions and the pair fails matching. |
| Identical outputs, including fixed B twice | Tie. Assignment diagnostic 0.5, strict pass 0. |
| A gain just below, exactly at, or just above the threshold | Only the last clears that check. Use zero as the subtrahend to avoid cancellation at equality. |
| Missing, refused, truncated, 7 rows, 65 columns, boolean, negative, float or overflow | Pair fails. Invalid prediction has no MMD². A valid sibling retains its own loss. |
| Same locked inputs in a different response order | Identical scores after joining by digest. An unknown key or conflicting duplicate stops replay. |
| 19/20 valid in one direction, then 18/20 | The first meets the 95% floor. The second makes the model unranked even if overall validity is high. |
| Three trials, only one success, empty common valid set | One pass in three attempts. Shared-input MMD² is null. |

Compare `score(...)["rows"]` with the oracle, then check `scorecard(...)["models"][name]["overall"]["pass_pct"]` in [paired_report.py](../evaluation/paired_report.py). Primary credit is `100 × passes / assigned attempts`. Keep the historical weighted report and the separate `≤ 1.10 × mean real redraw MMD²` statistic distinct.

### Count every failure once

Classify each assignment in this order. Count valid siblings first, then strict matching, then the two B gains. Keep request error codes in a separate table. This is the **17-model Modal pilot only**, one trial of 59 pairs each. Use these aggregates for arithmetic checks. A public checkout cannot independently reproduce the private records.

| Exclusive outcome | Pair attempts |
|---|---:|
| Neither output valid | 577 |
| Exactly one valid | 226 |
| Both valid, wrong assignment or tie | 31 |
| Matched, failed at least one B check | 113 |
| Passed | 56 |
| **Assigned** | **1,003** |

Check `31 + 113 + 56 = 200` complete pairs, `113 + 56 = 169` strict matches and `226 + 2 × 200 = 626` valid requests of 2,006. A zero with no complete pairs tells us nothing about matching. Test the counter with one synthetic pair per bucket. Minjun can reconcile private totals after checking the locks.

**Organizer reconciliation.** Have Minjun verify the existing locks against the [Modal grading code](../evaluation/gateway/modal_grade.py). On the organizer host only, read the verified trial’s `scores.json` and iterate over `models[model]["rows"]`. Require exactly 17 models and 59 different pair numbers per model. Sum the two `targets[*].valid` flags before consulting `match` and `passed`. Verify `valid` agrees with both flags. Use the strict `match` field for the third bucket. The diagnostic `assignment` gives half credit for ties. Return totals only. Treat missing records or mismatched checksums as an audit failure.

### Build the December 30 demo

Pass the five actions below as a custom policy to [practice.play](../evaluation/rehearsal/practice.py) on the synthetic 11/11/10 blocks from [test_rehearsal_v2.py](../tests/test_rehearsal_v2.py). Expand to 64 columns for the paired scorer. `play` runs all three conditions. Reset the action sequence at each new condition. Show one `distribution` trajectory and verify the blind view separately. The onboarding demo uses the default policy and can choose different rules.

```jsonl
{"probe":"marginal/all"}
{"probe":"marginal/nearest","incumbent":"marginal/all"}
{"probe":"cell-poisson/all","incumbent":"marginal/nearest"}
{"probe":"cell-poisson/nearest","incumbent":"marginal/nearest"}
{"commit":"marginal/nearest"}
```

Save the seed, support digest, ordered observation digests, actions, returned feedback and final commitment in the synthetic fixture or recreate them deterministically. Replay from a fresh state with recorded actions. Verify every observation and feedback value, `trace_sha256` and the separately locked commitment. Alter one feedback value and require rejection before any query read. A history hash alone does not bind the final commitment.

**After implementation**

```sh
python -m unittest discover -s tests -p 'test_mts_anshul_replay.py' -v
python -m tools.mts_anshul_replay --synthetic --seed 11
```

**Ready for review** when the example prints five decisions, checkpoints `1=marginal/all`, `2=marginal/nearest`, `4=marginal/nearest`, identical replay digests and the five synthetic bucket counts `1,1,1,1,1`. Put the two commands and the one-sided loss example in the PR. Ask Minjun to predict the verdict independently before revealing it, then demonstrate the tamper test. Record discrepancies and keep the original results intact.

## A2

**Separate provider failures from prediction failures before scaling.**

**Agent prompt for A2**

```text
Read docs/mts-anshul.md A2 and docs/modal-pilot.md. Add an offline health
summary in tools/mts_anshul_health.py and mocked tests in
tests/test_mts_anshul_health.py. Exercise stream timeouts, schema failures,
receipt verification, quarantine and resume. Preserve the old output policies,
all terminal attempts, and the 15-control requirement. Show a blocked and a
passing synthetic plan, the private replay checklist and a budget worksheet.
Use no network, credentials, live SDK calls, private records or paid requests.
```

**Run now**

```sh
python -m unittest discover -s tests -p 'test_modal*.py' -v
PYTHONPATH=tests python -m unittest test_paired_batch.TransportTests -v
```

Use the [pilot diagnostics](modal-pilot.md#what-blocked-the-first-streaming-rollout) to choose regression cases. An HTTP response can arrive without a valid prediction.

| Observed behavior | Reproduce with a fake stream or receipt | Expected handling |
|---|---|---|
| Both Gemma models returned HTTP 200 on all 236 requests combined, with zero valid matrices | Fence, 65 columns, duplicate `counts`, valid object | Keep old failures. Only the contractually valid payload passes. Exact original causes are unknown. |
| GLM returned a valid control after 933.5 seconds | Early role event, continuous data, delayed content | Accept a complete stream within the wall limit. Record first data and first answer separately. |
| Qwen used 249,152 output tokens and reached a length limit before answer content | Usage and length finish with no answer | Count truncation, retain usage, discard partial data. |
| Nemotron passed service listing, then returned three 502s with zero events | Successful listing followed by 502 | Mark service failure, halt further dispatch under the failed gate and preserve the receipt. |

1. Check [modal_format.py](../evaluation/gateway/modal_format.py), [modal_stream.py](../evaluation/gateway/modal_stream.py) and [validation](../evaluation/gateway/modal_validation.py). The streaming condition accepts a single `counts` key with 8 × 64 integers in `[0, 2147483647]`. Require the finish signal and `[DONE]`. Never repair a shape, strip a fence, save reasoning or log raw responses. Use synthetic sentinels to test redaction.
2. Test the 900-second first-data, 600-second idle and 3,600-second wall limits using mocks. Report `first_data_s`, `first_content_s`, `max_gap_s`, `elapsed_s`, events, timeout phase, HTTP status and usage when available. Missing usage stays unknown. Separate queuing, stalls, explicit limits, validation failures and unclassified failures.
3. Quarantine means **pause unsent work**. Preserve terminal failures in the denominator. An interrupted claim or ambiguous response needs reconciliation before resume. Only explicit HTTP 429 generation rejections permit backoff. Exercise concurrent claims and restarts against [modal_run.py](../evaluation/gateway/modal_run.py) and [modal_app.py](../evaluation/gateway/modal_app.py). Never resubmit to obtain a more favorable answer.
4. The first streaming check fell short of 15/15. Verify three unscored synthetic controls per model for all five designated models, including request hashes, revision checks where available and no pending receipts. Keep warmups separate. A changed transport requires its own condition. The measured streaming plan also caps concurrency at two per model and requires one valid first answer before the other 117. A blocked run remains incomplete.

**After implementation**

```sh
python -m unittest discover -s tests -p 'test_mts_anshul_health.py' -v
```

**Ready for review** when 14/15, missing receipts, a changed request and an interrupted claim each block the relevant dispatch. A full synthetic set should clear only the compatibility check. The offline summary must reconcile request counts with A1, including invalid and missing answers.

**Private replay and scale recommendation.** On the organizer host, verify the release, roster, frozen messages, model configurations and every lock before grading. Use [paired_batch.py](../evaluation/gateway/paired_batch.py) for native submissions and [modal_grade.py](../evaluation/gateway/modal_grade.py) for Modal locks. Both routes use the 59-pair preview. Check the aligned receiver panels for the 23 human donor controls and analyze that arm separately. Give Minjun the lock checksums, failure totals and usage for private grading. Preserve the 101-task run separately.

Give Will a comparison table by model revision, output policy, reasoning setting, concurrency, limits, completion, latency and spend. Separate the capped native run, provider-default Modal run and streaming condition. Several settings changed together. Freeze a matched budget and panel before collecting a new comparison. Quote **3 × 118 = 354 direct generations per model**, plus separate synthetic checks and selector turns. Include input/output tokens, billable reasoning where applicable, GPU time and startup. Count every scheduled trial. No choosing the best retry, model subset or trial after grading. Wait for data release and budget approval before any external run.

## A3

**Test whether feedback improves hidden performance and verify replay at scale.**

**Agent prompt for A3**

```text
Read docs/mts-anshul.md A3, evaluation/rehearsal/V2.md and the handoff in
CONTRIBUTING.md under “First joint check”. Extend A1 with
tools/mts_anshul_feedback.py, tools/mts_anshul_core.py and matching tests in
tests/test_mts_anshul_*.py. Use synthetic fixtures only. Keep the
existing eight choices and preview checks intact. Compare locked 1/2/4 checkpoints
on matched blind and distribution trajectories. Add negative controls for
leakage and a shared-request replay test. Return aggregate examples, test commands,
a list of checks still requiring the organizer, and a draft methods paragraph.
No model calls, policy training, hidden data, untrusted execution or submissions.
```

**Run now**

```sh
python -m unittest discover -s tests -p 'test_rehearsal*.py' -v
python -m unittest discover -s tests -p 'test_paired_core.py' -v
```

### Run one matched experiment

Use [environment.py](../evaluation/rehearsal/environment.py) for the eight rules. Each of `marginal`, `cell-poisson`, `shrink` and `poisson` has scopes `all` and `nearest`. The first pools B and ignores C. The second uses C to choose the nearest A anchor and samples from its B block. Two distinct queries can still select the same block.

1. Hold support, models, seeds, available choices, generation settings and resource limits fixed. Reset state between supports, seeds and conditions. Give each condition four distinct probes and one commitment. Blind gets its own actions only. Distribution adds three leave-one-anchor-out MMD² losses, their mean, detection error and spread error. Keep the existing `specificity` diagnostic separate. It uses held-out anchor rows, never the real query.
2. Read checkpoints from [practice.checkpoints](../evaluation/rehearsal/practice.py). The incumbents on turns 2 and 3 commit the choices at budgets 1 and 2. Turn 5 commits the choice at budget 4. These are prefixes of one four-probe policy. They do not measure how a policy would plan if told to stop early. Track actual tokens, time, completion and cost alongside equal probe counts.
3. Lock all histories and checkpoint choices before either C appears. Fit each selected rule on full A/B, apply it separately to each C and use common random draws across queries and conditions. Keep D and all feedback from grading with Minjun. [V2 grading](../evaluation/rehearsal/v2_score.py) averages five seeded draws and reports a tie-adjusted assignment diagnostic. For the new analysis, compute A1’s binary paired pass **per draw** before averaging. Keep these draws separate from independent model trials.
4. Compare distribution with blind at each checkpoint. Report `blind MMD² − feedback MMD²` and `feedback pass rate − blind pass rate`. Positive values favor feedback. Add fixed `marginal/nearest`, fixed Resample B and uniform choice among tried rules. Report ties, strict matches, choices ignoring C, switches, invalid trajectories and regressions. Show practice loss and hidden loss separately. Use Minjun’s donor-aware summaries for uncertainty.

**Test the scientific claim.** On separable synthetic anchors, use two different C blocks with the same seed. A pooled rule should produce identical forecasts and fail strict assignment. A nearest rule can separate them. Exchange the references and verify that assignment gain changes sign. Construct a case where practice improves and hidden loss worsens. Flag it in the report. [Earlier scripted results](../evaluation/rehearsal/V2.md) already show that better practice can coexist with little hidden gain.

**Test isolation.** Change C, D, pair order and hidden identifiers independently while holding A/B and the seed fixed. Every pre-commitment observation and action digest must remain unchanged. Reject an extra field, repeated probe, fifth probe, untried incumbent or commitment, altered trace and post-commit decision. Use spies to prove no early query or reference reads. No grading result may enter a subsequent observation. Preserve a failed trajectory and stop incomplete grading.

### Reuse identical direct requests safely

Run the [joint handoff check](../CONTRIBUTING.md#first-joint-check) before extending replay. The core uses `digest(request_packet(episode))`, including the outer `messages` field. Earlier single-query traces use `digest(packet["messages"])`. Joining those values directly loses the match. Keep the existing formats and use the core key for comparisons. The offline check exercises the scripted selector and identical-output control on the matched subset. A3 still needs to handle repeated requests across the full index.

[The index](../tools/paired_core.py) maps each `request_sha256` in `components.jsonl` to a task. Each ordered `first, second` in `pairs.jsonl` references two components. The [preview grader](../evaluation/paired_score.py) and [preview report](../evaluation/paired_report.py) require unique requests across pairs. Build a separate core replay path and retain those guards.

- Verify the manifest and the exact ordered feature panels. Bind reuse to one run, trial, split, model revision, configuration, seed and identical packet. Reject unknown or conflicting outputs. Never import old pilot predictions or transfer a selector’s state between conditions.
- For synthetic pairs `(x,y)` and `(x,z)`, expect three direct inputs, four slots and two pair attempts. Shuffle records and compare. Remove `x` and both pairs must fail while `y,z` still contribute valid-input losses. A damaged lock blocks verification. Distinguish it from a verified terminal missing response.
- For the whole development index, verify **15,804 inputs → 21,112 slots → 10,556 pairs** per direct model trial. This saves 5,308 duplicate generations when all reuse conditions match. Count each input once for fidelity and each assigned pair once for pass rate. Count interactive decisions separately.

**After implementation**

```sh
python -m unittest discover -s tests -p 'test_mts_anshul_feedback.py' -v
python -m unittest discover -s tests -p 'test_mts_anshul_core.py' -v
```

**Ready for review** when replay is order-independent, every missing response propagates, and isolation tests fail on deliberate leakage. Use the [joint check](../CONTRIBUTING.md#first-joint-check) before any expansion. Minjun keeps `comparison.jsonl` private. Verify counts and checksums, then return locked predictions, decisions and failure logs. The initial cortex candidate has 18 comparisons, 36 pairs and 72 direct inputs before exclusions. Reconcile the reviewed roster before interpreting results.

**Paper handoff.** Supply reproducible methods, a failure table and checkpoint curves split by transfer family. Show the animal-to-human result first. Include model versions, seeds, checksums, budgets, coverage and the control comparisons. Discuss the [copy-C shortcut](paired-batch.md#offline-checks-on-the-selected-pairs) with Minjun before making donor-specific claims. Keep feedback secondary. A null result is informative.

## A4

**Optional future proposal for executable estimators. Design only.**

**Agent prompt for A4**

```text
Write a design note in the response only. Describe a future opt-in executable
estimator track with A/B-only fitting, immutable commitment before C, isolated
inference and independent private grading. Draw the data flow, list failure
cases and estimate resource accounting. Keep the January protocol unchanged.
Do not write an executor, execute generated code, access private files, install
packages, contact services or change the repository.
```

Sketch `A/B → fit → seal code and state → isolated predict(C) → validate → private grade(D)`. Require a fresh sandbox for each query, no network, credentials, organizer mounts or persistent state, bounded CPU, memory, time and output, and a trusted validator outside the sandbox. Treat code and serialized state as untrusted. Cover attempted refits, cross-query memory, failures and replay integrity.

**Ready for discussion** when the note identifies who controls each boundary, what evidence would establish isolation, how budgets compare with the eight-choice task and what review would precede execution. Stop at the proposal. Will decides whether to open a separate track.
