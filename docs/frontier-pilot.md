# Frontier pilot

For the 59-pair experiment, use the [paired batch guide](paired-batch.md). Its requests, approvals and score reports are independent of this pilot.

The [completed direct pilot](#openai-and-anthropic-pilot-estimates) retained three OpenAI and three Anthropic models on 101 tasks each. The batch commands here apply to that original pilot only. See [Ankh Labs MTS next steps](../README.md#ankh-labs-mts-next-steps) for the paired benchmark. The [50-model candidate panel](model-panel.md) remains a historical planning catalog.

**Offline by default.** The repository contains candidate models and dated price estimates. Credentials, actual approvals and private results stay on the organizer host. From the repository root, print counts without contacting a provider.

```sh
.venv/bin/python -m evaluation.gateway
```

The command checks the local episode file against the combined release manifest and uses the runner’s sample assignments. Use `--root PATH` if the combined release lives outside `../datasets/combined`.

Run `.venv/bin/python -m evaluation.gateway --check-packets` to validate both pilot interfaces against measured cells locally. It checks the release, constructs direct inputs and replays the smaller three-arm rehearsal with a scripted policy. Only aggregate counts and maximum serialized packet sizes are returned for these checks. With `--config`, it also checks provider request sizes against the supplied input bounds. No credentials or model calls are involved.

## Local keys on macOS

Double-click [tools/connect-mac.command](../tools/connect-mac.command) in Finder or run it from the repository root. The helper uses Apple's Python 3 from the Command Line Tools. Create and paste one key at a time into the hidden Terminal prompts. Press Return after each paste. A blank response skips that provider and preserves its existing key.

1. In [OpenAI Platform](https://platform.openai.com/api-keys), create a project key with permission to call the Responses API.
2. In [Claude Console](https://platform.claude.com/keys/api-keys), create a **Developer API key** scoped to one workspace. If prompted, choose **Somewhere else**. [Organization-wide Claude keys](https://platform.claude.com/docs/en/get-api-key) require an extra workspace header that this adapter does not send.
3. In [Google AI Studio](https://aistudio.google.com/apikey), select the CellAnalogy Google Cloud project and create a Gemini Developer API key. Restrict it to the Gemini API (`generativelanguage.googleapis.com`). The helper recognizes [Google authorization keys and standard key formats](https://ai.google.dev/gemini-api/docs/api-key). Google enforces restrictions.

If your organization requires an application restriction, use [Cloud Console credentials](https://console.cloud.google.com/apis/credentials) to allow the runner’s exact public egress IP. Update the restriction if the address changes. A Mac-only address will exclude remote runners. Check [batch quotas](https://ai.google.dev/gemini-api/docs/rate-limits#batch-api) and [billing](https://ai.google.dev/gemini-api/docs/billing) separately before planning a batch run. The current adapter uses synchronous generation.

Each nonblank entry replaces the corresponding `CellAnalogy.openai`, `CellAnalogy.anthropic` or `CellAnalogy.google` item in the default macOS Keychain. The helper checks the saved value locally. Run `./tools/connect-mac.command status` to check for entries without printing or retrieving any secret. Neither step tests provider authentication, model access or billing. Keep keys out of chat, shell commands, approval files and Git. To remove a key, delete its item in Keychain Access and revoke it in the provider console.

The helper leaves your shell environment unchanged. For an approved run using Keychain, keep the runner and approval settings below and replace the final `--adapter` line in either collection example with this line. Set `family` to `openai`, `anthropic` or `google`. The Google adapter reads `GEMINI_API_KEY`.

```sh
  --adapter "$PWD/tools/connect-mac.command" adapter "$family" --config "$cfg" --live
```

The launcher passes only the selected provider's API key to the existing adapter. Setup alone never starts an evaluation or grants permission to release data or spend funds.

## Inspect the direct generation tasks

Run `python -m evaluation.pilot_catalog runs/pilot-catalog` in the alpha environment with a new output directory. The command verifies the combined release and creates two local files in runner order without making API requests.

- `tasks.csv` lists the transfer direction, tissue, assays, study donor codes, three ordered anchor labels and target for each assignment. Task numbers start at 1. Episode IDs refer to the full development release.
- Line N of `requests.jsonl` contains the exact frozen adapter input for task N. Give a model only that one record. Keep the index, other requests and grading data on the organizer host.

The index uses the same donor codes as the [donor inventory](../alpha/metadata/donors.csv). Each alpha-003 direction keeps one anchor and target combination and rotates donors. Different tasks can share a receiver donor and target. Neither file contains hidden reference counts.

## What each comparison measures

A frozen direct model receives A/B and C in one stateless request. It returns an 8 × 64 matrix of nonnegative integer counts. The host scores generated D against measured D later. There is no weight update, retrieval or added example. A public atlas may have appeared in pretraining, so call this zero-shot **for the withheld receiver type in that episode**. This experiment cannot establish pretraining exclusion.

A rehearsal model sees only A/B, instructions and its own arm’s history. It selects among eight rules in four probes and commits before C. The host applies the chosen rule to C. Compare blind, distribution and specificity feedback on identical supports and seeds. Equal decision counts and generation limits control the opportunity to improve. Report actual tokens, cost and elapsed time too. This tests feedback-guided selection within one episode. No policy training occurs.

| Alpha-003 scenario | Supports per model | Calls per model | Three-model gateway quote | Six-model comparison |
|---|---:|---:|---:|---:|
| Direct pilot, 24 directions | 101 | 101 | 303 | **606** |
| Separate rehearsal pilot, 8 animal-to-human directions | 29 | 435 | 1,305 | 2,610 |
| Balanced direct, up to eight templates per direction | 738 | 738 | 2,214 | 4,428 |
| Animal-to-human direct | 8,764 | 8,764 | 26,292 | 52,584 |
| Full direct | 24,190 | 24,190 | 72,570 | 145,140 |

Only the direct pilot ran. The synchronous gateway quotes one model per provider, including Google. The six-model column covers OpenAI and Anthropic. Suites overlap. Rehearsal counts assume three arms, four probes plus one commitment, one seed and no paired diagnostic tasks. Failures can terminate a trajectory early. Re-run the offline quote when the release changes.

## OpenAI and Anthropic pilot estimates

**Alpha-003 · December 24, 2026**. The retained comparison covers **606 assignments** across 24 transfer directions. The 202 Astra and Opus assignments are included. These USD estimates exclude Gemini, scoring and additional seeds.

**Change after launch.** We submitted 808 requests across eight models. After reviewing early completion and validity counts, we narrowed the pilot to six models, excluding the two lightweight models GPT-6 Luna and Claude Haiku 5.5. Preserve their attempts and any charges in the original submission records only. Report this change alongside the six-model results. The estimates below use the planning assumptions, independent of observed usage.

| Model and throughput source | Tokens/s | Standard at 1,100 | Standard at 4,096 | Batch at 4,096 | Serial time at 4,096 |
|---|---:|---:|---:|---:|---:|
| [GPT-6.3 Astra](https://artificialanalysis.ai/models/gpt-6-3-astra) | 52 | $14.17 | $26.27 | $13.13 | 2 h 13 min |
| [GPT-6.2 Sol](https://artificialanalysis.ai/models/gpt-6-2-sol) | 66 | $3.54 | $6.57 | $3.28 | 1 h 44 min |
| [GPT-6.1 Terra](https://artificialanalysis.ai/models/gpt-6-1-terra) | 61 | $1.77 | $3.28 | $1.64 | 1 h 53 min |
| **OpenAI subtotal** | — | $19.48 | $36.12 | $18.06 | 5 h 50 min |
| [Claude Opus 5.6](https://artificialanalysis.ai/models/claude-opus-5-6) | 123 | $7.08 | $13.13 | $6.57 | 56 min |
| [Claude Fable 5.2](https://artificialanalysis.ai/models/claude-fable-5-2) | 108 | $14.17 | $26.27 | $13.13 | 1 h 04 min |
| [Claude Sonnet 5.6](https://artificialanalysis.ai/models/claude-sonnet-5-6) | 154 | $3.54 | $6.57 | $3.28 | 45 min |
| **Anthropic subtotal** | — | $24.79 | $45.97 | $22.99 | 2 h 45 min |
| **All six** | — | $44.27 | $82.09 | $41.05 | 8 h 35 min |
| **Astra and Opus only** | — | $21.25 | $39.40 | $19.70 | 3 h 09 min |

**Cost.** The two scenarios count billed output tokens per request, including reasoning. The smaller one leaves little room for reasoning since a compact 8 × 64 array alone took 1,025–1,033 tokens in local baseline predictions. The larger one uses the [example configuration](../evaluation/gateway/example.json) allowance in full. Neither scenario predicts how often the model returns a complete array.

We counted the system and user strings after the gateway serialized the support packet, using `o200k_base` as a common local proxy. The 101 inputs totaled 1,215,162 tokens (mean 12,031). The earlier [panel estimate](model-panel.md) counted the support fields before sorting. Native tokenization, message overhead, caching, retries and premium processing can change the invoice. These estimates use the short-context global rates from [OpenAI](https://developers.openai.com/api/docs/pricing) and [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing). Totals use unrounded values.

```text
standard USD = (1,215,162 × input rate + 101 × output tokens × output rate) / 1,000,000
batch USD = standard USD / 2
serial minutes = 101 × output tokens / (60 × tokens per second)
```

**Timing.** Each model link gives the Artificial Analysis medium-effort end-to-end rate, including reasoning and initial latency, for other workloads. These projections assume no throttling and sufficient timeouts. The adapter uses provider defaults, including [high effort for Fable](https://platform.claude.com/docs/en/models/fable-5-2/overview). Check for truncation and record actual elapsed times before expanding. At 4,096 output tokens, Astra, Sol and Terra project to 62–79 seconds per request. The [adapter](../evaluation/gateway/adapter.py) uses a 45-second socket timeout and the [runner](../evaluation/runner.py) defaults to 60 seconds. Both need review before live collection.

**Batch.** The direct pilot has a [separate batch path](../evaluation/gateway/batch_pilot.py). [OpenAI](https://developers.openai.com/api/docs/guides/batch) has a 24-hour processing window. [Anthropic](https://platform.claude.com/docs/en/build-with-claude/batch-processing) reports most batches finish within an hour and unfinished requests expire after 24 hours. Check queue limits and data retention before choosing this route.

**Separate multi-turn pilot.** At 435 decisions per model and 512 billed output tokens per decision, the animal-to-human rehearsal adds an estimated $66.92 and 1 h 42 min for Astra and Opus, or $139.42 and 4 h 37 min for all six, serially. This uses 4,463,132 input tokens per model from local scripted trajectories. Each decision depends on earlier feedback. The simple throughput estimate is less reliable for these short responses.

## Six-model direct Batch pilot

This path fixes the 101 alpha-003 requests by digest and uses one batch per model. Each record contains the frozen system and user messages, request settings and an opaque join key. There are no shared threads, tools, donor codes, reference cells or model substitutions. OpenAI uses Responses with `store=false`, [explicit caching without breakpoints](https://developers.openai.com/api/docs/guides/prompt-caching) and file expiration set to two days for inputs and seven days for outputs. Anthropic uses Message Batches. Both services retain batch data. Use only approved inputs.

For a fresh study, `python -m evaluation.gateway.batch_pilot prepare sealed/NEW_STAGE` checks the release, rebuilds the packets and writes a private plan with approval off. New plans reserve $53.631 for 606 requests at the listed Batch rates, allowing 22,000 input tokens and 4,096 output tokens per call. The input allowance exceeds the largest serialized request body in bytes. Providers bill actual usage separately. Review the plan and obtain explicit release and spending approval before setting the approval fields, reference and cap. The submission command is `python -m evaluation.gateway.batch_pilot submit sealed/NEW_STAGE --provider PROVIDER --live` with one selected provider's environment key. It can spend money. Each model has an exclusive receipt before any POST. A repeated command skips existing receipts in that stage. Never recreate a stage or remove receipts to retry an uncertain submission.

For the **original eight-model stage**, preserve the approved plan and receipts. The Mac Keychain launcher supports read-only provider status checks and collection into local files. Use the original stage directory.

```sh
stage=sealed/alpha003-direct-eight
for provider in openai anthropic
do
  ./tools/connect-mac.command batch "$provider" status "$stage"
  ./tools/connect-mac.command batch "$provider" collect "$stage"
done
```

Collect terminal jobs before the files expire. The [importer](../evaluation/gateway/batch_results.py) restores assignment order, checks model identity and records malformed or missing predictions as failures. Provider completion counts alone do not establish valid output. Preserve usage records and reconcile them with provider billing. After locking all six active outputs, run `python -m evaluation score "$stage/MODEL_ID"` for each model in the six-model table. Avoid grading every directory in the original stage by wildcard. Measure elapsed time at the batch level. Per-request generation latency is unknown.

## Prepare a private quote for synchronous calls

```sh
umask 077
mkdir -p sealed/direct-pilot
cp -n evaluation/gateway/example.json sealed/direct-pilot/approval.json
```

Fill the private copy with explicit versioned model IDs for `openai`, `anthropic` and `google`. Use bare IDs, including for Google. Record a positive proposed `usd_cap` for the **entire stage across all three families**. Keep both approval flags false for quotes. No credentials belong in this file, the command line or the logs.

* `input_rate` and `output_rate` are conservative USD prices per million tokens. Cover every applicable tier, including cache or reasoning charges. The adapter uses provider sampling defaults, one completion, text output and no tools.
* Set `input_bound` to a verified maximum number of billable input tokens for that model, including provider overhead. The adapter also rejects request bodies whose byte count exceeds that number. This check alone cannot establish token usage.
* `output_limits` sets the per-request generation limit for each phase. If the provider can bill additional output outside that limit, include its verified maximum in `extra_output_bound`. Use zero only when the request limit covers all output. If the cost cannot be bounded, leave live access disabled.

```sh
.venv/bin/python -m evaluation.gateway --config sealed/direct-pilot/approval.json
```

`upper_usd` assumes every call uses the reviewed maximum. `within_fresh_cap` evaluates each row against a fresh cap with those prices. It grants no permission. Once all families have logged attempts for the phase, the same command also estimates the scenario using each family’s mean logged charge or reservation. Check completion rates and reconcile the provider bill before relying on that projection. A local ledger cannot enforce provider billing terms or account for unrelated projects.

## Authorization and collection

Before any transfer, obtain explicit approval for the selected release and fields, endpoints, retention terms, stage and maximum expenditure. Keep a private approval reference in `approval_ref` and set `data_release_approved` and `spending_approved` to true only for that approved stage. Keep the stage directory owner-only (`0700`). Use one unchanged config, adapter version and ledger per stage across providers. The organizer must run only the approved suite. The adapter receives no episode identifiers with which to authorize specific rows.

| Stage | `calls_per_family.predict` | `calls_per_family.decide` | Additional condition |
|---|---:|---:|---|
| `direct_pilot` | 101 | 0 | At most 101 direct calls |
| `rehearsal_pilot` | 0 | 435 | Multiples of 15, up to 1,515 decisions |
| `scale` | explicit limit | explicit limit | Fresh approval and `pilot_reviewed` set to true |

A trusted host supplies just the chosen provider’s environment variable. API contracts are [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create) with `OPENAI_API_KEY`, [Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create) with `ANTHROPIC_API_KEY` and [API version](https://platform.claude.com/docs/en/api/versioning) `2026-10-21` and [Google generateContent](https://ai.google.dev/api/generate-content) with `GEMINI_API_KEY`. The adapter sends one HTTPS POST to the corresponding fixed endpoint. It follows no redirects and performs no retries.

**The next two examples can transmit data and incur charges.** Use each only after its own approval. Repeat sequentially with `family` set to each provider. Keep `--adapter` last. The runner supplies `--phase predict` or `--phase decide` in a fresh working directory.

```sh
family=openai
py="$PWD/.venv/bin/python"
gateway="$PWD/evaluation/gateway/adapter.py"
cfg="$PWD/sealed/direct-pilot/approval.json"
model=$("$py" -c 'import json,sys; print(json.load(open(sys.argv[1]))["models"][sys.argv[2]]["model"])' "$cfg" "$family")
"$py" -m evaluation run "runs/direct-$family" --frozen --suite pilot \
  --name "$family-$model" --timeout 75 \
  --adapter "$py" -I "$gateway" --config "$cfg" --provider "$family" --live
```

For the smaller matched rehearsal, prepare the separately approved `sealed/rehearsal-pilot/approval.json` using the rehearsal row above. Keep the same family, model and paths to Python and the adapter.

```sh
cfg="$PWD/sealed/rehearsal-pilot/approval.json"
"$py" -m evaluation.rehearsal.v2 collect "runs/rehearsal-$family" \
  --animal-to-human-only --per-direction 1 --seeds 20261224 --no-pairs --timeout 75 \
  --adapter "$py" -I "$gateway" --config "$cfg" --provider "$family" --live
```

## Decide whether to scale

1. Check `ledger.sqlite3` next to the config with the offline quote. Every request first reserves its upper price atomically. Each row records time, requested and returned versions, provider, phase, request and configuration hashes, elapsed milliseconds, usage and microdollars. Preserve the matching private config and code. The ledger excludes raw prompts, responses, credentials and reasoning.
2. Reconcile attempts, errors and recorded versions against the runner logs. Invalid output consumes the call and reported usage. A timeout or unknown usage holds the full reservation. An outstanding reservation, unknown outcome, token overrun or changed config blocks further requests. Stop collection and review discrepancies before any fresh approval. Keep failure records and avoid selectively rerunning failures.
3. Lock all outputs before grading. Use `python -m evaluation score runs/direct-FAMILY` or `python -m evaluation.rehearsal.v2 score runs/rehearsal-FAMILY` with the relevant folder. Review valid response rates, matched-arm completion, latency, version stability and measured costs before choosing scope. Keep development results separate from held-out generalization.
4. If additional spend and data release are explicitly approved, use a new stage directory with the reviewed limits and fresh run paths. Prioritize animal-to-human coverage under a tight cap. Never reset a ledger to bypass a limit. A pilot cannot authorize another stage.
