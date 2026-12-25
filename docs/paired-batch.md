# Running the paired development pilot

The [paired launcher](../evaluation/gateway/paired_batch.py) accepts one fixed [alpha-003 preview](reconstructed-tasks.md#a-fixed-budget-candidate). Each model receives **118 requests for 59 pairs**. Only one C appears in each request. The grader checks the two forecasts together. Keep the [original 101-task pilot](frontier-pilot.md) and the 10,556-pair development inventory separate.

## Offline checks on the selected pairs

These are **local control results** for the December 25 roster. Each percentage is the donor- and direction-balanced rate at which both predictions matched the right targets and beat the fixed Resample B prediction on each target.

| Transfer | Pairs | Requests | Independent B draws | Unused real targets | Real targets exchanged |
|---|---:|---:|---:|---:|---:|
| Animal → human | 24 | 48 | 14.55% | 99.80% | 0.00% |
| Human → different human | 23 | 46 | 15.70% | 99.92% | 0.00% |
| Cross-assay | 12 | 24 | 24.08% | 84.75% | 9.58% |

The [control audit](../evaluation/paired_score.py) uses 100 seeded repetitions per sampling control. Each real draw uses eight distinct unused cells of the right type and receiver. Exclude all A/B/C/D rows across development. Giving both queries the same seeded B prediction passed zero pairs. In every arm, unused real draws beat independent B draws and exchanged real draws. Local Poisson ABC and shuffled-anchor results are also recorded in `controls.json`.

**The human control is susceptible to copying.** Drawing eight cells directly from C passed 84.63% of human donor pairs. Doing this within the human arm and drawing from B independently elsewhere scored 34.45% under the proposed 50/25/25 weights. Report this shortcut and each arm separately. A high human transfer score alone cannot establish donor specificity.

## Prepare on the organizer host

Use the [local development matrix](../alpha/README.md#local-data-layout) with the alpha dependencies. Choose a new private directory for a new study. For an existing stage, use `check` directly.

```sh
stage=sealed/alpha003-paired-preview
.venv/bin/python -m evaluation.gateway.paired_batch prepare "$stage"
.venv/bin/python -m evaluation.gateway.paired_batch check "$stage"
```

Both commands are offline. Preparation regenerates the [paired assignments](../evaluation/paired.py), verifies the release and exact roster, checks the three-donor rule, and confirms no hidden rows appear in any prompt. The human control uses distinct donors from one study and identical ordered receiver-selected RNA features on both sides. Only the paired route opts in to this donor format. Preparation runs local controls against D separately from message construction.

Review `plan.json`, `controls.json` and `approval.json` privately. The default panel is GPT-6.3 Astra and Claude Opus 5.6. To select different retained models, pass their exact IDs with `--models` at preparation. Do not create overlapping stages to retry a previous job. The stage binds the ordered messages, private assignment digest, model settings, provider payloads, control summary and scoring code. Changing the model list or inputs requires a new review.

For the default **236 generations**, the planning reservation is **$30.07584** at the [OpenAI](https://developers.openai.com/api/docs/pricing) and [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) Batch rates checked December 25, 2026. This uses 22,000 input and 4,096 output tokens per request. Body size is an additional local check. Actual tokenization, account terms and usage determine billing. Verify current pricing, credit, quota and data retention before authorizing a stage. The reservation is a local estimate.

## Submit only after approval

A fresh stage has zero approved spend and both approval flags set to false. The original pilot's approval does not cover this preview. Obtain approval for this exact release, provider destinations, settings, retention and spending limit. Only then record the approval reference, set the reviewed `usd_cap` for the entire stage, and enable `data_release_approved` and `spending_approved` in the private `approval.json`. Preserve `plan_sha256`.

The following commands **send data and can incur charges**. Use one per approved provider from the same stage with [local Keychain entries](frontier-pilot.md#local-keys-on-macos). The dedicated launcher checks the complete plan and control gate before upload.

```sh
./tools/connect-mac.command paired-batch openai submit "$stage"
./tools/connect-mac.command paired-batch anthropic submit "$stage"
```

Each model has one exclusive receipt before any upload or creation attempt. A prior reservation with no confirmed batch ID requires reconciliation. Preserve all receipts, including errors. Never delete a receipt to retry. Only the provider payloads with opaque random IDs and frozen messages go to the [OpenAI Batch API](https://developers.openai.com/api/docs/guides/batch) or [Anthropic Message Batches](https://platform.claude.com/docs/en/build-with-claude/batch-processing).

## Collect, lock and grade

Read provider status and collect terminal jobs before their output files expire. Collection restores the original order by opaque ID, rejects duplicate or unexpected IDs, and records refusals, truncations, invalid arrays and missing requests. An empty download from a completed job blocks locking. Retry collection without resubmitting.

```sh
for provider in openai anthropic
do
  ./tools/connect-mac.command paired-batch "$provider" status "$stage"
  ./tools/connect-mac.command paired-batch "$provider" collect "$stage"
done
.venv/bin/python -m evaluation.gateway.paired_batch score "$stage"
```

Anshul locks all planned models before Minjun grades. Scoring runs offline and verifies the predictions, roster, wire messages and grader before calculating distances. Every pair requires two valid forecasts. With a common B-derived bandwidth, mean correct MMD² must beat the exchanged mean, and each target must beat the same seeded Resample B draw. Each gain must exceed 10⁻¹². Invalid outputs have no distance or rank and fail the joint test.

Keep `scores.json`, all predictions, usage, row assignments, IDs and receipts private. Publish only reviewed aggregates. For each model report raw MMD² ranks, valid inputs, valid pairs, pairs solved, the [weighted percentage](../README.md#reporting-rules-to-freeze-before-the-paired-run), and the separate comparison with 1.10 times mean real-redraw loss. In the human donor arm the direction field identifies the animal-to-human comparison it mirrors. Each arm and direction combination has only three or four receiver donors. Report descriptive leave-one-donor-out ranges and mark incomplete comparisons. Reconcile usage against provider billing.
