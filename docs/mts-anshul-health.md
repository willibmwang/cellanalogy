# A2 · Inference reliability

## Offline checks

Run from the repository root with the [alpha environment](../CONTRIBUTING.md#start-from-a-clean-checkout).

```sh
python -m unittest discover -s tests -p 'test_modal*.py' -v
PYTHONPATH=tests python -m unittest test_paired_batch.TransportTests -v
python -m unittest discover -s tests -p 'test_mts_anshul_health.py' -v
python -m tools.mts_anshul_health --synthetic
```

| Synthetic case | Observed result |
|---|---|
| 14/15 valid, missing or pending receipt, changed request or revision | Blocked. Warmups cannot replace controls |
| 15/15 valid | Compatibility only. No measured dispatch |
| HTTP 502 or invalid first answer | First failure retained, remaining 117 unsent |
| HTTP 502 and 503 on requests 47 and 48 | 46 valid, 2 failed, 70 unsent. Restart stayed paused. After review, only the 70 unsent requests ran |
| Three separate HTTP 502s with intervening HTTP 200 responses | All 118 attempts recorded once, including an invalid matrix |
| Concurrent claims, interruption and restart | One submission per claim race. An unresolved claim blocked restart. With 116 saved outcomes, only two requests went to the mock |
| A1 reconciliation | Six assigned, five terminal. Three valid, one invalid, one truncated, one missing. One pair each with zero, one and two valid answers |
| Two adjacent failures in packet order, on different pairs | One complete pair out of three. Reordering receipts preserved the result. Swapping the failure codes failed reconciliation |

## Streaming pause

The proposed threshold is **two consecutive HTTP 5xx responses per model**, counted in request order. After the first valid answer, the runner keeps at most two requests in flight. After one 5xx it waits for the next result before sending more. A second consecutive 5xx pauses unsent work for that model. A non-5xx breaks the streak. The original first-answer check and non-streaming policies are unchanged.

On restart, saved receipts reproduce the pause. After investigating and confirming recovery, the organizer can append the displayed incident digest to the `reviewed_service_pauses` list in the private stage's `approval.json` (create the list if absent). Keep all existing approvals and receipts intact. The digest covers the plan, model, request position and both receipts. Resume through the normal checks. Neither failed request is retried.

## Comparison for Will

**Scale decision — blocked.** The [December streaming check](modal-pilot.md#what-blocked-the-first-streaming-rollout) fell short of 15/15. The synthetic demo does not clear that check. Several settings changed together, so the pilot cannot isolate the effect of streaming.

| Condition | Output policy | Reasoning | Concurrency per model | Limits | Completion | Latency | Actual spend |
|---|---|---|---|---|---|---|---|
| Native Batch | Capped array | Default | Provider managed | 4,096 output tokens | 84/118 complete pairs | Unknown | Unknown |
| Modal default | Array, no client cap | Default | Up to 12 shared or 24 dedicated | 900 s read | 200/1,003 complete pairs | Unknown | Unknown |
| Modal streaming | Strict `counts` object, no client cap | Default | First answer alone, then up to 2 | 900 s first data, 600 s idle, 3,600 s total | Incomplete | No measured run | Unknown |

The [December 25 preview](../leaderboard/results.json) covered one trial of 59 pairs per model. Native returned 186/236 valid matrices and Modal default returned 626/2,006. A complete pair requires two valid matrices. Of 1,003 assigned Modal pairs, [169 matched both targets and 56 passed](../CONTRIBUTING.md#what-the-pilot-taught-us). Verify terminal request counts, latency and spend privately. Missing usage stays unknown.

<details>
<summary>Per-model coverage and separate human donor results</summary>

| Model | Revision | Condition | Valid requests /118 | Complete pairs /59 | Human donor passes /23 |
|---|---|---|---:|---:|---:|
| Claude Opus 5.6 | Unknown | Native Batch | 68 | 25 | 15 |
| GPT-6.3 Astra | Unknown | Native Batch | 118 | 59 | 21 |
| GPT-OSS 120B | Unknown | Modal default · dedicated | 96 | 40 | 13 |
| Gemma 4 26B A4B IT | `20da991ab4af` | Modal default · dedicated | 0 | 0 | 0 |
| Gemma 4 31B IT | `3548789868c5` | Modal default · dedicated | 0 | 0 | 0 |
| Muse Glimmer 30B | Unknown | Modal default · dedicated | 67 | 23 | 1 |
| Nemotron 3 Ultra 550B | Unknown | Modal default · dedicated | 13 | 2 | 1 |
| Nemotron 3.5 Lightning 30B | Unknown | Modal default · dedicated | 41 | 9 | 2 |
| Nemotron 3.5 Super VL 120B | Unknown | Modal default · dedicated | 18 | 2 | 0 |
| Qwen 3.5 397B | Unknown | Modal default · dedicated | 91 | 35 | 10 |
| Qwen 3.6 35B | Unknown | Modal default · dedicated | 40 | 7 | 0 |
| Qwen 3.8 27B | Unknown | Modal default · dedicated | 0 | 0 | 0 |
| DeepSeek V4.1 Flash 1214 | Unknown | Modal default · shared | 1 | 0 | 0 |
| GLM 5.3 Flash | Unknown | Modal default · shared | 5 | 0 | 0 |
| GLM 5.4 | Unknown | Modal default · shared | 39 | 10 | 4 |
| Inkling 2 Small | Unknown | Modal default · shared | 2 | 0 | 0 |
| Kimi K3.1 Pro | Unknown | Modal default · shared | 69 | 19 | 5 |
| Muse Spark Open 816B | Unknown | Modal default · shared | 103 | 45 | 12 |
| Qwen 4 35B | Unknown | Modal default · shared | 41 | 8 | 2 |

[Gemma revision prefixes](modal-pilot.md#gemma-format-check) are the only verified revisions available here. On the aligned donor controls, native models passed 36 of 46 assigned pairs and Modal default models passed 50 of 391. [Copying C passed 19/23](paired-batch.md#offline-checks-on-the-selected-pairs), so a pass alone cannot establish donor specificity.

</details>

## Private replay checklist

**Pending on the organizer host.** Keep private records out of Git and agent sessions. Start with these offline checks of the existing stages. They do not grade predictions.

```sh
.venv/bin/python -m evaluation.gateway.paired_batch check sealed/alpha003-paired-preview
.venv/bin/python -m evaluation.gateway.modal_pilot status sealed/alpha003-modal-open-output
```

- [ ] Verify alpha-003, the 59-pair roster, 118 frozen requests, model configurations, revisions and every prediction lock before grading. Preserve the 101-task run and early capped Modal attempts separately.
- [ ] For streaming, verify three unscored controls per designated model, all 15 request hashes, matching revisions where available and no pending receipts. Exclude warmups. Require a valid first measured answer before the other 117.
- [ ] Pause unsent work until interrupted claims and ambiguous responses are reconciled. Only explicit HTTP 429 generation rejections permit backoff. Preserve every terminal failure in the denominator.
- [ ] Use [paired_batch.py](../evaluation/gateway/paired_batch.py) for native submissions and [modal_grade.py](../evaluation/gateway/modal_grade.py) for Modal locks. For A1, key each receipt by the SHA-256 of its original message line (excluding the newline) and join to the scorer's `request_sha256`. [Packet order](../evaluation/paired.py) hides pair membership. Keep invalid answers, use `None` for missing and `UNSENT` only for confirmed unsent slots.
- [ ] Verify the ordered receiver panels for all 23 human donor controls and report that arm separately. Give Minjun lock checksums, failure totals and usage privately for grading.

## Budget worksheet

**3 × 118 = 354 direct generations per model per condition.** Freeze a matched panel and budget before collection. Keep changed transports in separate conditions. Count every scheduled trial. Never select the best retry, model subset or trial after grading.

For a new Modal comparison, use the same model revisions, 59 pairs, reasoning settings, concurrency and spending ceiling in both conditions. Freeze token and time limits before collection. Report any unavoidable differences. Keep the capped native pilot separate.

Record one row per model revision, condition and trial.

| Model / revision | Policy, reasoning, concurrency, limits | Terminal / assigned | Valid / assigned | Latency p50 / p95 | Estimated / actual spend |
|---|---|---|---|---|---|
| Pending | Verify against plan | — | — | — | — |

| Cost item | Calculation |
|---|---|
| Token billing | Multiply input, output and separately billable reasoning tokens by their respective rates per million, then divide by 1,000,000. Count reasoning once |
| GPU billing | GPU count × billed hours × hourly rate. Record startup separately and include it once |
| Other calls | Itemize 15 unscored streaming controls, warmups and selector turns separately from direct generations |

For the default native panel (Astra and Opus), 354 requests each at 22,000 input and 4,096 output tokens imply 7,788,000 input and up to 1,449,984 output tokens per model. The [historical estimate](paired-batch.md#prepare-on-the-organizer-host) was **$90.23** for both models combined. Modal rates, GPU time and startup remain unverified. Wait for data release and budget approval before any external run.
