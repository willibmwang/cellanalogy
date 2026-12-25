# How often can a model recover two missing cell populations?

**Proposed follow-up for alpha-003 · 25 December 2026.** Aim for the strongest eligible model to solve roughly half of a biologically varied development set. A pass should require evidence that the generated populations correspond to the requested cell types and improve on using only the recipient's anchors. The proposed **40–60%** range is a design goal for the weighted paired pass rate. We will report the measured result wherever it lands.

The original [101-task pilot](frontier-pilot.md) has one target per direction and no two queries on identical A/B. It cannot be rescored as this experiment. Keep its assignments, scores and failures intact. [Raw generated-versus-D MMD²](../evaluation/README.md#ranking-and-statistical-decisions) stays the primary fidelity measure. Keep the [10% real-cell comparison](../evaluation/results/mmd/README.md#a-descriptive-score-out-of-100) and formal direction-level inference separate. A paired pass makes a weaker claim than agreement with real-cell variation.

The [reconstructed roster](reconstructed-tasks.md) uses a second way to select 59 pairs. See the [new batch launcher, grader and measured controls](paired-batch.md) for that roster. The controls below refer to the first proposal only.

## What earns a pass

One task contains two independent generations. Give the same model the same A and B in isolated calls with different query populations C₁ and C₂. Both types are absent from the anchors. Keep the tissue, donor on each side, ordered feature panels, anchor rows, instructions and budgets identical. The model sees only one query per call. Hide the pairing, order, cell-type labels, other answers and receiver samples D₁ and D₂. Keep the original frozen A/B prefix and named features. Any fitting in a separate fitted track must finish on A/B before C is visible.

For example, if C₁ represents B cells and C₂ represents T cells, two indistinguishable forecasts should fail even when they look like real cells from this donor. A model that produces two very different populations must still get the assignments right.

1. **Both outputs are valid.** Each prediction has eight rows of 64 nonnegative integer counts in receiver order. Either refusal, timeout, truncation or malformed matrix loses the pair. Count every assignment. No selective retries or repairs.
2. **The correct pairing wins.** Write Lᵢⱼ for the existing MMD² between forecast i and Dⱼ. The mean of L₁₁ and L₂₂ must be lower than the mean of L₁₂ and L₂₁.
3. **Both populations improve on the same baseline.** Draw eight rows from B once with the existing seeded [Resample B](../evaluation/worker.py). Compare this identical draw with both actual targets. L₁₁ and L₂₂ must each beat their respective baseline loss. A large gain on one target cannot compensate for a miss on the other.

Use the existing B-derived bandwidth and kernels. All three loss improvements must exceed 10⁻¹². A tie fails this joint criterion. Keep the existing half-credit statistic for [assignment alone](../evaluation/targets.py). Report both components, paired validity, pass counts and the pass rate after exchanging the two forecasts. Exchanging answers costs no model calls. Monitor performance under repeated random B draws to assess sensitivity to the single seeded baseline.

## Proposed development set

| Transfer | Fixed A/B pairs | Generation requests per model | Weight | Question |
|---|---:|---:|---:|---|
| Human donor → different human donor | 23 | 46 | 25% | Can the model transfer a type within one study, tissue and RNA assay? |
| Animal → human | 24 | 48 | 50% | Can it recover the target across species in seven directions? |
| Cross-assay | 12 | 24 | 25% | Can it transfer between RNA and protein or accessibility in four directions? |
| **Total** | **59** | **118** | **100%** | **Two distinct queries per pair** |

Within each arm, average repeats within pair, pairs within receiver donor, donors within direction, then directions equally. For human donor transfers, keep the originating animal-to-human comparison as the grouping variable to preserve matching. Report the weighted percentage alongside the unweighted number solved out of 59. The easier arm can contribute at most 25 points. Report within-arm difficulty empirically. Assays, tissues and target identities differ across arms, so score differences do not isolate a species or technology effect.

- **Selection.** Reuse the existing [deterministic sample](../evaluation/rehearsal/target_audit.py) of one eligible target pair and anchor combination per direction with all its donor rotations. Select the animal-to-human and assay directions before evaluating model outputs. Every anchor and both target types require at least three jointly eligible donors per side. Keep 32/32/16 visible cells and eight hidden cells per query. No new studies. Simultaneous species and assay changes remain outside this release.
- **Easier arm.** Hold human B, D₁, D₂ and the B-selected panel fixed. Use a distinct human giver from the same study. Sort distinct human B blocks in each original direction by the release-seeded digest and use the next donor cyclically. Take that donor's A and two C populations from the reciprocal tasks and align them to the receiver panel. One repeated receiver block collapses to a single pair. Compare against sampling eight rows from C. This check can reward copying, so test sensitivity to the receiver separately before discussing personalization.
- **Separation.** The 36 existing cross-domain supports differ from the original pilot's A/B packets. Development donors, individual cells, panels and hidden groups can recur. Treat all 59 pairs as development. Never expose earlier episodes to workers. The [spleen partition](spleen.md) remains untouched. Its 36 primary single-query episodes support a separate descriptive confirmation after lock. Do not infer a paired score on that partition without verifying joint eligibility first.

## What we checked offline

Run `.venv/bin/python -m tools.audit_paired_plan` from the repository root with the local development alpha. The [design audit](../tools/audit_paired_plan.py) verifies the release, reconstructs the sample and prints aggregates. It does not change the official scorer, send requests, load frontier predictions or access the confirmation partition.

| Local control | Pairs | Correct assignment | Beat B on both | Passed | Passed after exchange |
|---|---:|---:|---:|---:|---:|
| Copy C, human donor transfer | 23 | 96.24% | 82.37% | **78.61%** | 3.76% |
| Independent B draws, animal → human | 24 | 50.12% | 31.52% | **17.57%** | 17.69% |
| Poisson ABC, animal → human | 24 | 23.81% | 0% | **0%** | 0% |
| Independent B draws, cross-assay | 12 | 49.50% | 34.00% | **20.17%** | 19.00% |
| Poisson ABC, cross-assay | 12 | 25.00% | 25.00% | **25.00%** | 0% |

The seeded Resample B returns the same forecast for both queries and always fails the strict assignment test. Independent B draws are a stronger negative control. They reach about 50% on assignment alone without seeing C. Always report the exchanged result and the advantage over this negative control. A single pass can happen by chance.

**A simple strategy reaches 33.48% under the proposed weights.** It copies C within the human RNA assay and draws independently from B everywhere else. It uses no cross-domain mapping. Include this strategy in the results and report 50% as about 16.5 percentage points above that reference on this sample. A useful model should also outperform query-blind controls on the animal-to-human arm. The reference is specific to this task mix.

For the positive control, draw eight unused cells of the correct type and donor for **each** forecast. Exclude all A/B/C/D rows across development. Recheck the three-donor constraint on both sides after requiring enough cells for both targets. The two columns below compare controls on exactly the same pairs.

| Matched subset | Pairs | Independent B draws | Real target draws |
|---|---:|---:|---:|
| Animal → human | 21 in 6 directions | 17.61% | **99.29%** |
| Cross-assay | 9 in 3 directions | 15.22% | **79.44%** |

Each sampling control averages 100 seeded repetitions per pair, without replacement within each eight-cell set. Repetitions can reuse cells and add no donors. The table measures the proposed paired pass. It uses a different denominator and criterion from the 10% tolerance score. These controls establish a measurable range. The leading model's position in that range is unknown.

## Execution and decision rules

| Stage | Deliverable and decision |
|---|---|
| Dec 25–31 | Build private paired packets in a new stage. Verify the 59 pairs, shared supports, distinct donors, exact input and output schemas, absence of D and all join keys. Run offline format checks. Predeclare model versions, common output allowance, execution settings, ordering, repetitions, spend cap, weights and comparison rules. Freeze hashes before submission. |
| Jan 1–7 | After separate approval for the data and budget, start with one OpenAI and one Anthropic model, 236 generation calls. Quote the exact serialized requests at the approved token caps before launch. The original batch launcher is pinned to 101 calls and must stay unchanged. Use reviewed paired inputs and new receipts. Lock all outputs before grading. |
| Jan 8–15 | Report all systems, including incomplete ones. For the lead-model check, require the existing ≥95% valid outputs in every direction in every arm. Also show pair coverage and refusal, truncation and schema counts. With these small groups a single failure can disqualify a model. Review costs before adding models. Keep Gemini, Luna and Haiku outside the panel. |
| Jan 16–19 | Freeze methods and collect any approved confirmation outputs before inspecting outcomes. Report raw MMD², control comparisons, individual receivers and leave-one-receiver-out ranges. Keep small groups descriptive. Report pretraining uncertainty and reuse of public studies. |
| Jan 20–26 | Prepare the paper with animal-to-human results first, cross-assay results separately, and a limitations table. Keep the fixed-cost eight-choice feedback study secondary. Hold any RL training for follow-up. |

**How to respond to the results**

- **Low coverage or no qualifying model.** Report the interface failure. Diagnose it with synthetic arrays and a separately versioned format study before further spending. Do not interpret invalid matrices as evidence of failed biological reasoning.
- **Below 40% with high coverage.** Inspect assignment and per-target gains separately. If identity is weak, test explicit feature correspondences available from A/B. If count fidelity is weak, test a fixed numerical sampling aid. Keep any assisted generation in a separate track with its own controls.
- **40–60%.** Check that exchanging forecasts reduces passes, that models improve over query-blind sampling, and that results persist across donors. Proximity to 50% alone is insufficient. Run the existing donor-swap diagnostic before making donor-specific claims.
- **Above 60%.** Check for copying, data overlap and narrow target coverage. Extend a future version with matched harder transfers selected by metadata, retaining this version as a reference.

Publish the frozen results in every case. Any redesign needs a new version and a fresh evaluation. Do not tune the margin, choose tasks by observed wins, drop failures, or reweight arms after seeing model scores.
