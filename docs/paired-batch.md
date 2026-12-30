# Running the paired development pilot

The [paired launcher](../evaluation/gateway/paired_batch.py) accepts one fixed [alpha-003 preview](reconstructed-tasks.md#a-fixed-budget-candidate). Each model receives **118 requests for 59 pairs per trial**. Only one C appears in each request. The grader checks the two forecasts together. Keep the [original 101-task pilot](frontier-pilot.md) and the 10,556-pair development inventory separate.

## Reading the scorecard

The [scorecard](../evaluation/paired_report.py) adapts the [DrugDiscoveryBench pass-rate convention](https://labs.scale.com/leaderboard/drugdiscoverybench) to a deterministic test against measured cells. A full run gives every pair three attempts. The two generations in an attempt must match their correct references better on average than the swapped assignment, and each must beat Resample B. Credit is binary. A refusal, timeout, invalid matrix or missing generation fails the pair.

| Measure | How to read it |
|---|---|
| **Pass rate** | 100 × solved pair attempts / all assigned pair attempts. The denominator is 59 in one pilot trial or 177 in three trials. Average all attempts, including failures. |
| **Donor-balanced pass rate** | In each arm, average repeated attempts per pair, pairs per receiver, receivers per direction, then directions equally. Weight the resulting arm rates by 24/59, 23/59 and 12/59 for animal → human, human → human and cross-assay. |
| **Mean MMD²** | Lower values indicate closer agreement with measured D. Average over valid generations. Also compare the same inputs on which every model returned a valid prediction in the same trial. An empty comparison has no mean. |
| **Real-cell comparison** | Count generations with MMD² ≤ 1.10 × the mean MMD² of real redraws against the same D. Divide by all assigned generations. Every preview target has spare cells. This descriptive rate cannot establish biological equivalence. |
| **Validity** | Divide valid matrices by all 118 or 354 requests. Also count fully valid pairs. Pool trials within each arm and direction. Below 95% validity in any direction, show the score as unranked. |

**December 25 pilot.** Astra 6.3 and Opus 5.6 each completed one trial. The new aggregation is retrospective. The original per-trial `scores.json` retains the 50/25/25 analysis and individual MMD² ranks. The offline command below verifies the original locks, regrades against D, checks any existing grades and writes a separate aggregate `scorecard.json`. It makes no provider requests.

```sh
.venv/bin/python -m evaluation.gateway.paired_batch score sealed/alpha003-paired-preview
```

The report includes the overall results, each arm and per-trial pass rates. Repeated trials measure generation variability on the same donors. They do not increase the biological sample size.

The [Modal open-weight pilot](modal-pilot.md) uses the same roster and grader. Its output budget differs from the native pilot. Report the two conditions separately.

## Offline checks on the selected pairs

The [paired robustness audit](paired-robustness.md) is mandatory alongside new scorecards. Both native and Modal scoring write a separate `robustness-v2.json` with Stratified B, anchor swaps, alternative reference thresholds and changes in model order. Use the read-only replay command for historical comparisons. Withhold donor-specific generalization claims pending separate receiver-panel and target-exchange checks.

These are **local control results** for the December 25 roster. Each percentage is the donor- and direction-balanced rate at which both predictions matched the right targets and beat the fixed Resample B prediction on each target.

| Transfer | Pairs | Requests | Independent B draws | Unused real targets | Real targets exchanged |
|---|---:|---:|---:|---:|---:|
| Animal → human | 24 | 48 | 14.55% | 99.80% | 0.00% |
| Human → different human | 23 | 46 | 15.70% | 99.92% | 0.00% |
| Cross-assay | 12 | 24 | 24.08% | 84.75% | 9.58% |

The [control audit](../evaluation/paired_score.py) uses 100 seeded repetitions per sampling control. Each real draw uses eight distinct unused cells of the right type and receiver. Exclude all A/B/C/D rows across development. Giving both queries the same seeded B prediction passed zero pairs. In every arm, unused real draws beat independent B draws and exchanged real draws. Local Poisson ABC and shuffled-anchor results are also recorded in `controls.json`.

**The human control is susceptible to copying.** Taking the first eight rows of C in each request passed 19 of 23 human donor pairs without using B. Sampling eight rows from C over 100 repetitions gave a donor- and direction-balanced pass rate of 84.63%. Doing this within the human arm and drawing from B independently elsewhere scored 34.45% under the proposed 50/25/25 weights. Report this shortcut and each arm separately. A high human transfer score alone cannot establish donor specificity.

## Prepare on the organizer host

Use the [local development matrix](../alpha/README.md#local-data-layout) with the alpha dependencies. Choose a fresh private directory. For an existing stage, use `check` directly. For a new full evaluation use three trials. Single-trial preparation remains available for pilots with `--trials 1` (the compatibility default).

```sh
series=sealed/alpha003-paired-three
.venv/bin/python -m evaluation.gateway.paired_batch prepare "$series" --trials 3
.venv/bin/python -m evaluation.gateway.paired_batch check "$series"
```

Both commands are offline. Preparation regenerates the [paired assignments](../evaluation/paired.py), verifies the release and exact roster, checks the three-donor rule, and confirms no hidden rows appear in any prompt. The human control uses distinct donors from one study and identical ordered receiver-selected RNA features on both sides. Only the paired route opts in to this donor format. Preparation runs local controls against D separately from message construction.

The series binds the three plans and the reporting code in `series.json`. Each of `trial-1`, `trial-2` and `trial-3` has fresh request IDs, the same model panel, assignments, provider settings and controls, and its own approval and receipts. Review `plan.json`, `controls.json` and `approval.json` privately in each directory. The default panel is GPT-6.3 Astra and Claude Opus 5.6. To select different retained models, pass their exact IDs with `--models` at preparation. Never copy a trial or replace a poor run. Changing the model list or inputs requires a new review.

The default panel needs **236 generations per trial** or **708 for three trials**. The December 25 planning estimate is $30.07584 per trial or $90.22752 total at 22,000 input and 4,096 output tokens per request. Actual usage and account terms determine billing. Verify current [OpenAI](https://developers.openai.com/api/docs/pricing) and [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) Batch rates, credit, quota and data retention before authorizing the series.

## Submit only after approval

A fresh stage has zero approved spend and both approval flags set to false. The original pilot's approval does not cover this preview. Obtain approval for this exact release, provider destinations, settings, retention and spending limit. Only then record the approval reference, set the reviewed `usd_cap` for the entire stage, and enable `data_release_approved` and `spending_approved` in the private `approval.json`. Preserve `plan_sha256`.

The following commands **send data and can incur charges**. Review the total series budget and approve each trial separately. Use [local Keychain entries](frontier-pilot.md#local-keys-on-macos). Run each approved provider once per trial directory, changing `stage` for the second and third trials.

```sh
stage="$series/trial-1"
./tools/connect-mac.command paired-batch openai submit "$stage"
./tools/connect-mac.command paired-batch anthropic submit "$stage"
```

Each model has one exclusive receipt before any upload or creation attempt. A prior reservation with no confirmed batch ID requires reconciliation. Preserve all receipts, including errors. Never delete a receipt to retry. Only the provider payloads with opaque random IDs and frozen messages go to the [OpenAI Batch API](https://developers.openai.com/api/docs/guides/batch) or [Anthropic Message Batches](https://platform.claude.com/docs/en/build-with-claude/batch-processing).

## Collect, lock and grade

Read provider status and collect terminal jobs before their output files expire. Collection restores the original order by opaque ID, rejects duplicate or unexpected IDs, and records refusals, truncations, invalid arrays and missing requests. An empty download from a completed job blocks locking. Retry collection without resubmitting.

```sh
for stage in "$series/trial-1" "$series/trial-2" "$series/trial-3"
do
  for provider in openai anthropic
  do
    ./tools/connect-mac.command paired-batch "$provider" collect "$stage"
  done
done
.venv/bin/python -m evaluation.gateway.paired_batch score "$series"
```

Anshul locks all planned models before Minjun grades. Scoring runs offline and verifies the predictions, roster, wire messages and grader before calculating distances. Every pair requires two valid forecasts. With a common B-derived bandwidth, mean correct MMD² must beat the exchanged mean, and each target must beat the same seeded Resample B draw. Each gain must exceed 10⁻¹². Invalid outputs have no distance or rank and fail the joint test.

If any job is still running, repeat collection later. Score from the series root after all batches have locked. The launcher checks every trial before grading any of them and rejects reused request IDs or provider batches. Keep predictions, usage, row assignments, IDs, receipts and per-trial `scores.json` private. Publish only reviewed aggregates. Follow the [reporting rules](../CONTRIBUTING.md#reporting-rules-to-freeze-before-the-paired-run). In the human donor arm the direction field identifies the animal-to-human comparison it mirrors. Each arm and direction combination has only three or four receiver donors. Report descriptive leave-one-donor-out ranges and mark incomplete comparisons. Reconcile usage against provider billing.
