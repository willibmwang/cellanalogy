# A 50-model panel for OmniGenoBench

**Recommendation for the January study** · Start with GPT-6.3 Astra, Claude Opus 5.6 and Gemini Carbon. They exercise the three existing API adapters. Then give 50 models the same 101 direct tasks and reserve deeper testing for 12 prespecified models, one per developer. The panel includes flagship reasoning systems and smaller models to test whether higher cost helps transfer. These are candidates, with no live benchmark results yet.

[50 exact model IDs and endpoints](model-panel.csv) · [Four retention alternatives](model-alternates.csv) · [Gateway and approval process](frontier-pilot.md) · [Scoring protocol](../evaluation/README.md)

## Choosing what to test

| Selection | Reason to include it |
|---|---|
| 1–3, first pilot | Compare [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra), [Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview) and [Gemini Carbon](https://ai.google.dev/gemini-api/docs/models/gemini-4-carbon) before expanding. Test output shape, truncation, copying and billed usage. |
| 1–12, primary | Cover 12 developers, including DeepSeek, Qwen, Moonshot, Z.ai, MiniMax, Mistral and StepFun. Compare the same systems under species, tissue, cohort and assay shifts. This is the set to prioritize on the 738-task suite. |
| 13–30, breadth | Add model families and alternative checkpoints. In particular, compare Claude Fable, Opus and Sonnet, and Gemini Carbon, Neon and Helium. Keep prices, reasoning settings and completion failures visible. |
| 31–50, efficiency | Compare lower-cost or smaller choices, including GPT-6 Luna, Claude Haiku, Qwen4 35B, Gemma 4 31B and both gpt-oss sizes. Check whether they can match a flagship on hidden MMD² while responding to C. |

The first three are a subset of the 12. The order defines study roles, with no claim about the order of biological performance. The 50 entries span 23 catalog developer namespaces. They are related by shared training, model families or distillation. Treat the receiver donors as the units of biological replication.

## What “available” means

On December 24, 2026, all 50 entries had distinct canonical model slugs in the [OpenRouter public catalog](https://openrouter.ai/api/v1/models) with text input and output, chat completions and no listed expiration. Each selected [endpoint](https://openrouter.ai/docs/api_reference/models) reported status 0, at least 95% prior-day uptime, at least 32,768 context tokens and at least 4,096 completion tokens. The CSV links to the exact model and live endpoint data for every row. We excluded batch routes, free replicas, automatic routers and higher-throughput copies as extra entries. No account entitlements, credits, region access or completion behavior have been verified.

Twelve rows have proposed native IDs for the existing [OpenAI](https://developers.openai.com/api/docs/models), [Anthropic](https://platform.claude.com/docs/en/models/overview) and [Google](https://ai.google.dev/gemini-api/docs/models) adapter families. It currently takes one model per provider per configuration. The other 38 need an additional integration, such as an approved OpenRouter adapter. The CSV is a planning document and confers no authorization. Native API access and a routed endpoint can differ in cost, retention and behavior.

Before collecting results, freeze the endpoint, quantization, version, reasoning and token settings, prompt and data hashes. Check the [routing controls](https://openrouter.ai/docs/guides/routing/provider-selection) and disable unplanned fallback. Verify the returned version and actual provider for each run. Keep the same route for any pilot observations reused at scale. If the route or prompt changes, rerun the entire corresponding condition after approval.

## Data retention

I preferred routes appearing on the [zero data retention list](https://openrouter.ai/api/v1/endpoints/zdr). The dated list matched the chosen model and provider tag for **46 of 50**. Review the [scope and exceptions](https://openrouter.ai/docs/guides/features/zdr) and separately approve data sharing, including any intermediary. A router listing does not establish a direct API account’s retention terms. In particular, [Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview) ordinarily requires 30-day retention unless the organization qualifies for an exception.

For a panel restricted to listed zero-retention routes, use these [four alternatives](model-alternates.csv) in the indicated slots. These changes alter the model mix. Record the choice before testing. None of the alternatives counts as an extra primary entry.

| Slot | Proposed model | Alternative |
|---|---|---|
| 2 | Claude Opus 5.6 | Claude Opus 5.5 |
| 7 | Qwen4 Max | Kimi K3 |
| 13 | Claude Fable 5.2 | GPT-5.5 |
| 28 | SubQ Savant 1.5 | GLM 5.3 |

## Direct generation cost scenarios

The existing 101 prompts averaged **12,028 tokens** using the local o200k_base tokenizer on system and user content. The range was 11,425–12,397. Compact baseline arrays used 1,025–1,033 visible tokens. Actual tokenization varies, and 28 entries have mandatory reasoning in the public catalog. A shared cap can truncate the array after reasoning. Measure actual token usage, refusals and incomplete responses before scaling. A single 8 × 64 answer has 512 integer entries.

| Models × 101 tasks | Requests | 1,100 output | 4,096 output | 12,000 output |
|---|---:|---:|---:|---:|
| First three | 303 | $28 | $53 | $116 |
| Primary 12 | 1,212 | $52 | $93 | $201 |
| All 50 | 5,050 | $98 | $177 | $382 |
| 50 with four substitutions | 5,050 | $99 | $178 | $388 |

Each column assumes that many **billed** output tokens per request, including reasoning charged at the output rate. Compute each row by summing 101 × (12,028.307 × input rate + billed output × output rate) / 1,000,000 across the selected endpoints. Prices are in USD from the linked endpoint metadata. These scenarios exclude provider overhead, tax, fees, caching, retries, multi-turn work, additional seeds and price changes. They are planning estimates, with no hard upper bound implied.

With unchanged settings, reusing the first 101 assignments and expanding only the primary 12 to 738 takes **12,694 distinct requests**, about **$764** at the middle scenario. Repeating all 24,190 development tasks on all 50 would cost about **$42,285** under the same assumptions. Reserve the unscored spleen tasks for the locked comparison.

## What to report

For each model, show valid responses out of all assigned tasks, raw generated-versus-D MMD², comparison with resampling B, B-row copy rate, and cost. A model can ignore C and still score well. The 101-task pilot has only one template per direction and cannot establish target sensitivity. Use [paired C changes](../evaluation/targets.py) in the deeper study and report donor swaps separately. Keep the 10% real-cell comparison independent of the raw rank. Test fixed-cost feedback separately from direct generation.

For biological context, [TranscriptFormer](https://github.com/czi-ai/transcriptformer) is a promising cross-species comparator. [scGPT](https://github.com/bowang-lab/scGPT) and [Cell2Sentence](https://github.com/vandijklab/cell2sentence) are additional research options. Their native feature spaces, pretraining exposure and count decoding need separate validation. Do not count them as direct JSON models without demonstrating the same output contract.

## Candidate roster

### Primary models

| Slot | Model and catalog link | Proposed route | USD per million in / out | Listed ZDR |
|---:|---|---|---:|---|
| 1 | [GPT-6.3 Astra](https://openrouter.ai/openai/gpt-6.3-astra) | `openai` | 8 / 40 | yes |
| 2 | [Claude Opus 5.6](https://openrouter.ai/anthropic/claude-opus-5.6) | `anthropic` | 4 / 20 | no |
| 3 | [Gemini 4 Carbon](https://openrouter.ai/google/gemini-4-carbon) | `google-vertex/global` | 4 / 20 | yes |
| 4 | [Grok 4.7](https://openrouter.ai/x-ai/grok-4.7) | `xai/zdr` | 2 / 6 | yes |
| 5 | [Muse Wonder](https://openrouter.ai/meta/muse-wonder) | `google-vertex/global` | 4 / 20 | yes |
| 6 | [DeepSeek V4 Pro 0813](https://openrouter.ai/deepseek/deepseek-v4-pro-0813) | `deepinfra/fp8` | 1.3 / 2.6 | yes |
| 7 | [Qwen4 Max](https://openrouter.ai/qwen/qwen4-max) | `alibaba/us-east-1` | 1.425 / 4.275 | no |
| 8 | [Kimi K3.1 Pro](https://openrouter.ai/moonshotai/kimi-k3.1-pro) | `together` | 2 / 10 | yes |
| 9 | [GLM 5.4](https://openrouter.ai/z-ai/glm-5.4) | `amazon-bedrock/global` | 1.4 / 4.4 | yes |
| 10 | [MiniMax M4](https://openrouter.ai/minimax/minimax-m4) | `fireworks` | 0.8 / 3.1 | yes |
| 11 | [Mistral Large 4](https://openrouter.ai/mistralai/mistral-large-4-0) | `mistral/zdr` | 0.7 / 2.1 | yes |
| 12 | [Step 5](https://openrouter.ai/stepfun/step-5) | `together` | 1 / 2.7 | yes |

### Breadth comparisons

| Slot | Model and catalog link | Proposed route | USD per million in / out | Listed ZDR |
|---:|---|---|---:|---|
| 13 | [Claude Fable 5.2](https://openrouter.ai/anthropic/claude-fable-5.2) | `anthropic` | 8 / 40 | no |
| 14 | [Claude Sonnet 5.6](https://openrouter.ai/anthropic/claude-sonnet-5.6) | `google-vertex/global` | 2 / 10 | yes |
| 15 | [GPT-6.2 Sol](https://openrouter.ai/openai/gpt-6.2-sol) | `openai` | 2 / 10 | yes |
| 16 | [Gemini 4 Neon](https://openrouter.ai/google/gemini-4-neon) | `google-vertex/global` | 3 / 15 | yes |
| 17 | [Gemini Helium](https://openrouter.ai/google/gemini-helium) | `google-vertex/global` | 1.5 / 7.5 | yes |
| 18 | [Amazon Ergo](https://openrouter.ai/amazon/ergo-1.0) | `amazon-bedrock/global` | 1 / 3 | yes |
| 19 | [Command A+](https://openrouter.ai/cohere/command-a-plus) | `cohere/fp8` | 0.3 / 1.5 | yes |
| 20 | [MiMo-V2.6-Pro](https://openrouter.ai/xiaomi/mimo-v2.6-pro) | `deepinfra/fp8` | 0.387 / 0.783 | yes |
| 21 | [Hy4](https://openrouter.ai/tencent/hy4) | `together` | 0.834 / 2.501 | yes |
| 22 | [INTELLECT-4](https://openrouter.ai/prime-intellect/intellect-4) | `primeintellect/mxfp8` | 0.1 / 0.4 | yes |
| 23 | [Beam 1.0 501B A23B](https://openrouter.ai/reflection/beam-1.0-501b-a23b) | `reflection` | 0.125 / 0.4 | yes |
| 24 | [Ling 3.2 Air](https://openrouter.ai/inclusionai/ling-3.2-air) | `featherless/fp8` | 0.5 / 1 | yes |
| 25 | [Nemotron 3 Ultra](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b) | `baseten/fp4` | 0.6 / 2.4 | yes |
| 26 | [Inkling](https://openrouter.ai/thinkingmachines/inkling) | `modal/nvfp4` | 1.2 / 5 | yes |
| 27 | [Motif 3](https://openrouter.ai/motif-technologies/motif-3) | `kt/nvfp4` | 0.3 / 1.2 | yes |
| 28 | [SubQ Savant 1.5](https://openrouter.ai/subquadratic/subq-savant-1.5) | `subquadratic` | 0.05 / 0.25 | no |
| 29 | [Muse Spark Open](https://openrouter.ai/meta/muse-spark-open) | `together` | 1.25 / 4.25 | yes |
| 30 | [GPT-6.1 Terra](https://openrouter.ai/openai/gpt-6.1-terra) | `openai` | 1 / 5 | yes |

### Efficiency comparisons

| Slot | Model and catalog link | Proposed route | USD per million in / out | Listed ZDR |
|---:|---|---|---:|---|
| 31 | [GPT-6 Luna](https://openrouter.ai/openai/gpt-6-luna) | `openai` | 0.1 / 0.5 | yes |
| 32 | [Claude Haiku 5.5](https://openrouter.ai/anthropic/claude-haiku-5.5) | `google-vertex/global` | 0.1 / 0.5 | yes |
| 33 | [DeepSeek V4.1 Flash 1214](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214) | `cohere/fp8` | 0.1 / 0.375 | yes |
| 34 | [Qwen4 35B A3B](https://openrouter.ai/qwen/qwen4-35b-a3b) | `coreweave/bf16` | 0.06 / 0.36 | yes |
| 35 | [Mistral 5 Flash](https://openrouter.ai/mistralai/mistral-5-flash) | `mistral/zdr` | 0.105 / 0.3 | yes |
| 36 | [Mistral 5 Nano](https://openrouter.ai/mistralai/mistral-5-nano) | `mistral/zdr` | 0.0525 / 0.15 | yes |
| 37 | [MiniMax M3.1 Flash](https://openrouter.ai/minimax/minimax-m3.1-flash) | `together` | 0.15 / 0.6 | yes |
| 38 | [Muse Glimmer 1.5](https://openrouter.ai/meta/muse-glimmer-1.5) | `deepinfra/fp4` | 0.3 / 1.2 | yes |
| 39 | [Muse Ember 1.1](https://openrouter.ai/meta/muse-ember-1.1) | `google-vertex/global` | 0.07 / 0.35 | yes |
| 40 | [MiMo-V2.6-Flash](https://openrouter.ai/xiaomi/mimo-v2.6-flash) | `featherless/fp8` | 0.25 / 0.8 | yes |
| 41 | [Hy4.1 flash](https://openrouter.ai/tencent/hy4.1-flash) | `deepinfra/fp4` | 0.056 / 0.2248 | yes |
| 42 | [GLM 5.3 Flash](https://openrouter.ai/z-ai/glm-5.3-flash) | `together` | 0.15 / 0.5 | yes |
| 43 | [Inkling 2 Small](https://openrouter.ai/thinkingmachines/inkling-2-small) | `together` | 0.3 / 1 | yes |
| 44 | [Inkling 2 Mini](https://openrouter.ai/thinkingmachines/inkling-2-mini) | `inferact-vllm/openrouter` | 0.15 / 0.5 | yes |
| 45 | [Nemotron 3.5 Lightning](https://openrouter.ai/nvidia/nemotron-3.5-lightning) | `coreweave/bf16` | 0.05 / 0.16 | yes |
| 46 | [Gemma 4 31B](https://openrouter.ai/google/gemma-4-31b-it) | `deepinfra/fp8` | 0.2 / 0.4 | yes |
| 47 | [gpt-oss-120b](https://openrouter.ai/openai/gpt-oss-120b) | `deepinfra/bf16` | 0.037 / 0.17 | yes |
| 48 | [gpt-oss-20b](https://openrouter.ai/openai/gpt-oss-20b) | `deepinfra/bf16` | 0.03 / 0.14 | yes |
| 49 | [Gemini 3.5 Flash Lite](https://openrouter.ai/google/gemini-3.5-flash-lite) | `google-vertex/global` | 0.3 / 2.5 | yes |
| 50 | [Qwen3.8 27B](https://openrouter.ai/qwen/qwen3.8-27b) | `deepinfra/fp8` | 0.15 / 1.875 | yes |
