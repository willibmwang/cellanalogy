# Planning runtime for four hosted models

These are **inference estimates** as of December 24, 2026. No frontier predictions have been collected. One pass uses a fresh request per task. The full development pass contains 24,190 requests per model, 96,760 across the four. It excludes extra seeds, rehearsal, donor interventions, grading and the sealed spleen set.

## What to budget

The first four time columns assume ten simultaneous requests **per model** and 4,096 generated tokens including reasoning. The last column assumes one request at a time. Both require timeouts long enough to complete generations.

| Model | Pilot · 101 | Balanced · 738 | Animal to human · 8,764 | Full · 24,190 | Full serial |
|---|---:|---:|---:|---:|---:|
| GPT-6.3 Astra | 14–21 min | 1.6–2.3 h | 19–28 h | 53–76 h | 22–32 days |
| Claude Fable 5.2 | 7–11 min | 47–71 min | 9–14 h | 25–39 h | 11–16 days |
| Claude Opus 5.6 | 6–8 min | 41–53 min | 8–10 h | 22–29 h | 9–12 days |
| Gemini 4 Neon | 6–10 min | 39–67 min | 8–13 h | 21–36 h | 9–15 days |

These spans compare two published speed scenarios. They are not confidence intervals or guaranteed bounds. For all four running concurrently with sufficient quotas, the slowest model determines wall time. The four serial runs take approximately 51–75 days in total if executed one after another. The subset columns overlap and should not be added.

## Calculation

Use the medium-effort end-to-end rate from Artificial Analysis in the first scenario. In the second, use first-token latency plus output time at the first-party median rates in [i10X's December 23 endpoint audit](https://i10x.ai/news/claude-opus-5-6-speed-latency-vs-5-5-cloud-hosts). That audit used a 30-minute window. Neither measurement used OmniGenoBench prompts.

| Model and end-to-end source | End-to-end tokens/s | Streaming tokens/s | First token (s) |
|---|---:|---:|---:|
| [Astra](https://artificialanalysis.ai/models/gpt-6-3-astra) | 52 | 37 | 2.64 |
| [Fable](https://artificialanalysis.ai/models/claude-fable-5-2) | 108 | 77 | 4.54 |
| [Opus](https://artificialanalysis.ai/models/claude-opus-5-6) | 123 | 104 | 3.64 |
| [Neon](https://artificialanalysis.ai/models/gemini-4-neon) | 130 | 82 | 4.03 |

```text
seconds_A = ceil(tasks / parallel_requests) × generated_tokens / end_to_end_rate
seconds_B = ceil(tasks / parallel_requests) × (first_token_seconds + generated_tokens / streaming_rate)
```

The [pilot inputs](model-panel.md) averaged 12,028 tokens under a common tokenizer. A compact baseline array takes roughly 1,025 visible tokens. Reasoning and formatting can increase output substantially. Changing the cap may change both speed and valid output rate. For example, if the provider permits 60,000 input tokens/minute, processing 24,190 prompts of 12,028 tokens has a lower bound of about 81 hours per model even with unlimited workers and no other traffic. Check whether providers share limits between models.

## Execution constraints

The [runner](../evaluation/runner.py) currently iterates serially. The [gateway](../evaluation/gateway/adapter.py) also rejects a new request while another reservation is outstanding in the same ledger. Its 45-second network timeout and the runner's 60-second default can interrupt generation. The parallel plan requires bounded scheduling, shared atomic spending reservations that support concurrent in-flight calls, quota checks and longer timeouts. Keep the approved cap intact. No new inference is authorized by these estimates.

Once approved, time the 101-task pilot first. Report elapsed time, billed tokens, valid output rate and throttling by model. Use observed sustained tasks per minute to project a full pass, including any failures in the denominator. Keep D on the grading host. Compare the [descriptive score out of 100](../evaluation/results/mmd/README.md#a-descriptive-score-out-of-100) on the same eligible tasks, together with raw MMD² and the separate direction-level test.
