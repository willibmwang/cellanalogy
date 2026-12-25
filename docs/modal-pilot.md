# Modal open-weight pilot

This **single trial** uses the [same 59 pairs, 118 prompts and paired pass rule](paired-batch.md#reading-the-scorecard) as the native pilot. The [panel](../evaluation/gateway/modal_panel.json) specifies seven shared Model APIs and ten dedicated endpoints. Only the two frozen messages for one request travel to the inference service. The organizer keeps the pair mapping, terminal traces, usage and measured D locally.

**Output budget change.** The initial 4,096-token condition stopped early after frequent truncation. Preserve those attempts and their costs separately. The revised trial starts each model at the first request, omits both output-limit fields and uses provider defaults. An endpoint can impose its own limit or produce reasoning tokens before its answer. The revised trial cannot support a fixed-budget comparison against the capped Astra and Opus results. Keep one outcome per assignment. Never combine the better of two outputs.

## Find a running pilot

Select the launch workspace and environment in [Modal Apps](https://modal.com/apps). Open **cellanalogy** or follow the dashboard link printed at launch. The [private App](../evaluation/gateway/modal_app.py) runs the inference calls and logs the model, assignment index and status. Each launch creates an [ephemeral App](https://modal.com/docs/guide/apps) that stops when the command exits. A short connectivity check has its own entry.

**Keep the organizer computer online until collection finishes.** It schedules work, saves terminal outcomes and grades predictions against measured D. For the first provider-default pilot, the App took over unsent work partway through collection. Earlier requests and active local queues remain in the same local results folder. Use local status for totals across both routes.

The underlying services have names beginning with `ca-59-`. The seven shared models appear under [Model APIs](https://modal.com/model-apis) and the ten dedicated GPU services under [Endpoints](https://modal.com/endpoints). A stopped endpoint drops off the active list. A live endpoint confirms service availability. Check the local records for completed assignments and timeouts.

These commands are read-only. Set `profile` and `env_name` to the launch profile and environment for the CLI checks.

```sh
.venv/bin/python -m evaluation.gateway.modal_pilot status sealed/alpha003-modal-open-output
.venv/bin/modal app list --profile "$profile" --env "$env_name"
.venv/bin/modal endpoint list --profile "$profile" --env "$env_name"
```

Each model has 118 assignments. A lock records all outcomes, including failures. An `ok` response passed the format checks. Only the offline grader determines whether a pair passed the biological criteria. The client waits up to 900 seconds for a network read even when the output token limit is omitted.

## Organizer workflow

Use the alpha Python environment with `modal==1.7.1`, a reviewed native preview stage and a fresh private folder. The [preparation command](../evaluation/gateway/modal_pilot.py) is offline and defaults to no release or spending approval.

```sh
stage=sealed/alpha003-modal-open-output
.venv/bin/python -m evaluation.gateway.modal_pilot prepare "$stage" \
  --source sealed/alpha003-paired-preview --profile "$profile" --environment "$env_name"
.venv/bin/python -m evaluation.gateway.modal_pilot status "$stage"
```

For an existing run, use only the status command. Verify the roster, profile, environment, final input, model revisions, permissions and pricing before a new launch. Record the authorization in the private approval file with both flags and its matching plan digest. Shared rates in the panel are dated estimates per million uncached input and output tokens. Dedicated charges depend on hardware and time, including startup. Reconcile both with the workspace invoice.

After approval use one authenticated [shared Model API](https://modal.com/docs/guide/model-apis) or [dedicated endpoint](https://modal.com/docs/guide/endpoints) per panel entry. Use the exact repository ID. Name the endpoint `ca-59-` followed by the panel key. In Modal CLI 1.7.1, shared models require `--shared`. For dedicated models use zero minimum containers, one maximum, no buffer and a 60-second scale-down window. Keep proxy credentials out of Git and logs.

Set `MODAL_PROXY_TOKEN_ID` and `MODAL_PROXY_TOKEN_SECRET` for the approved environment only. Pass one or more panel keys in a single command to group them in one App. The example uses a single key in `slug`. The optional `--probe` checks the model listing from the App and can wake a dedicated GPU. A live endpoint can still be loading weights. The App retries the model listing every 15 seconds for up to 20 minutes on HTTP 429, 502, 503 or 504. This check runs before reserving a generation. A credential or model mismatch stops the launch. **The live command sends billable inference requests.**

```sh
source .venv/bin/activate
python -m evaluation.gateway.modal_pilot run "$stage" "$slug" --probe
python -m evaluation.gateway.modal_pilot run "$stage" "$slug" --live
```

The [worker](../evaluation/gateway/modal_worker.py) receives a single approved request at a time. The App mounts only the transport code, routing information and checksums. Temporary Modal Secrets provide the endpoint credential. Each assignment requires a local reservation and an atomic claim in a temporary [Modal Dict](https://modal.com/docs/reference/modal.Dict). Keep a single organizer in charge of a model. When resuming, first confirm the previous sender exited and reconcile any pending reservations. Preserve completed records, including timeouts. Stop each temporary endpoint by its own ID after collection and remove any temporary credentials. Closing the App alone does not stop separately provisioned endpoints.

The transport validates the first response path before dispatching the remaining assignments. It uses at most 12 concurrent shared requests or 24 dedicated requests per model. Rate rejections wait for backoff. Recorded inference timeouts and transport errors count as misses. An interrupted reservation blocks repeat submission until reconciled. Never repair an invalid matrix or retry an answer for quality. Do not enable tools or pass previous completions to a later request.

## Gemma format check

On December 25, 2026, both Gemma models returned HTTP 200 for all 118 pilot requests each. We verified each request digest, the model aliases and both prediction locks. The strict decoder recorded 236 invalid outputs. The original records omit response text and specific rejection reasons, so we cannot reconstruct individual failures. All 236 configurations passed a local test with known-valid synthetic replies.

We ran [unscored synthetic controls](../evaluation/gateway/modal_format.py) on the same model revisions. Each model received one artificial species, donor and assay transfer packet per condition. Each packet used 32 A, 32 B and 16 C rows. We kept the original system instruction and user input fixed between the original and [JSON schema](https://docs.sglang.io/docs/advanced_features/structured_outputs) conditions. Only the latter constrained decoding to eight rows of 64 nonnegative integers. The controls used no measured D and received no biological score. We left every original pilot result unchanged.

| Model and revision | Original prompt, valid | Same prompt with schema, valid | Original failures |
|---|---:|---:|---|
| Gemma 4 26B A4B IT (`20da991ab4af`) | 0/3 | 3/3 | One valid matrix inside a Markdown fence. Two replies still failed JSON parsing after removing the outer fence. |
| Gemma 4 31B IT (`3548789868c5`) | 0/3 | 3/3 | One valid matrix inside a Markdown fence. Two matrices each had one row of 65 counts. |

All six original-prompt outputs used Markdown fences. Accepting a single fence would have recovered two synthetic cases. Padding or dropping counts could change which feature each column represents. Keep the original scores intact and report any future schema-constrained comparison separately, under consistent rules for all participating models. A valid shape alone says nothing about MMD² against measured D.

A third condition kept decoding unconstrained and explicitly requested 8 × 64 integers without Markdown. The 31B model passed two of three controls and returned 66 columns on the third. For 26B, one response had 62 columns, one reached the provider length limit at 249,301 output tokens and one result was unavailable after Modal preempted a worker. The replay guard blocked a duplicate submission. The six schema controls used 1,556–1,561 output tokens each. These small samples support a format check only.

The [worker](../evaluation/gateway/modal_worker.py) now records response structure, JSON parsing, row widths and count-type checks on strict rejections. It discards the rejected text, values and reasoning. These diagnostics stay outside the scoring trace.

## Streaming validation and second pilot

The first pilot used non-streaming requests and a 900-second socket timeout. Keep its records, timeouts and invalid answers intact. In a separate trial we change how answers are delivered, constrain the output format and limit simultaneous requests. A difference between trials could reflect any of those changes.

### Five-model check

Use [three synthetic controls](../evaluation/gateway/modal_format.py) each for DeepSeek V4.1 Flash 1214, GLM 5.3 Flash, Inkling 2 Small, Qwen3.8 27B and Nemotron Ultra. Start with the species transfer, then run donor and assay transfer concurrently. No measured cells, model reasoning or raw answers enter the control report. Earlier compatibility probes with a bare array stay outside this check. DeepSeek rejected that schema because the root had to be an object.

All five models receive the same schema. The root must have exactly one key, `counts`, containing eight arrays of 64 nonnegative 32-bit signed integers. The [stream reader](../evaluation/gateway/modal_stream.py) rejects duplicate keys, extra fields, invalid counts and incomplete streams. It unwraps only the specified object. Models retain their default reasoning settings and receive no client output-token limit.

The [offline check](../evaluation/gateway/modal_validation.py) reconstructs the three inputs for each service and checks their hashes and receipts. Require all 15 to return valid matrices before scaling up. A successful check establishes protocol compatibility on those examples. It does not estimate biological quality or guarantee a lower timeout rate.

### What blocked the first streaming rollout

The December 25 validation failed the 15-of-15 requirement. These examples from the unscored controls illustrate three distinct outcomes.

| Observation | Interpretation |
|---|---|
| GLM 5.3 Flash returned a valid matrix after 933.5 seconds. Its first data arrived at 1.2 seconds and its longest event gap was 0.74 seconds. | An active stream can outlast the earlier 900-second wait. |
| Qwen3.8 27B passed species and donor transfer. Its assay request used 12,992 input and 249,152 output tokens, then reported a length limit before emitting answer content. | The provider can exhaust the context even with no client cap. Extra time alone cannot recover an answer. |
| Nemotron Ultra passed the model listing probe, then failed endpoint health checks. All three requests returned HTTP 502 with zero data events. | A successful listing cannot establish readiness for a long prompt. Test increasing synthetic input sizes on an isolated service before repeating validation. |

Preserve those failures. Exclude service warmups from both the 15 checks and the measured pilot. Any change to reasoning settings needs a separately labeled evaluation condition.

### Separate evaluation condition

Prepare a fresh stage with the same paired source, then inspect the control receipts. These commands do not submit requests.

```sh
stage=sealed/alpha003-modal-stream-counts
.venv/bin/python -m evaluation.gateway.modal_pilot prepare "$stage" --stream-counts \
  --source sealed/alpha003-paired-preview --profile "$profile" --environment "$env_name"
.venv/bin/python -m evaluation.gateway.modal_validation sealed/stream-smoke-01 "$stage"
```

The stage uses `ca-counts-59-` endpoints and a separate approval digest. Its raw 118 packets, ordered feature data and grader match the original condition. The generated request changes the response instruction to specify the object and includes the schema. The control check exits with a nonzero status until all 15 pass. Include `"control_directory": "stream-smoke-01"` in the approved stage's private approval file to identify the sibling directory containing the checks. The launcher rechecks those receipts and compares reported revisions for the five tested models. Shared APIs may omit a revision. Use the same `run` and `status` commands above with this stage.

- Run at most two requests per model. Validate the served model before the first generation. Each model must return a valid first matrix before dispatching its other 117 assignments. Preserve any failed first answer for investigation. Never silently switch a model to a different output contract.
- Wait up to 15 minutes for the first data event, 10 minutes between events and 60 minutes in total. The 65-minute Modal Function budget leaves time for cleanup.
- Save time to first data, time to first answer content, maximum event gap, total duration, usage when available, and timeout phase. The first event may carry only a role. Separate reasoning fields count as activity and are discarded.
- Retry only an explicit HTTP 429 with backoff. Keep ambiguous failures and interrupted reservations out of the retry queue. Compare coverage, validity, latency and paired scores separately by condition.

## Offline scoring

With all 17 prediction locks in place, run the [grader](../evaluation/gateway/modal_grade.py) locally.

```sh
.venv/bin/python -m evaluation.gateway.modal_grade "$stage"
```

Keep the scorecard, request records, endpoint details and raw results private. For any publication, report validity, truncations, shared-input MMD², paired pass rates and actual usage separately by model and output policy.
