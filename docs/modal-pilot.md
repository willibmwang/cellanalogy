# Modal open-weight pilot

This **single trial** uses the [same 59 pairs, 118 prompts and paired pass rule](paired-batch.md#reading-the-scorecard) as the native pilot. The [panel](../evaluation/gateway/modal_panel.json) specifies seven shared Model APIs and ten dedicated endpoints. Only the two frozen messages for one request travel to the inference service. The organizer keeps the pair mapping, terminal traces, usage and measured D locally.

**Output budget change.** The initial 4,096-token condition stopped early after frequent truncation. Preserve those attempts and their costs separately. The revised trial starts each model at the first request, omits both output-limit fields and uses provider defaults. An endpoint can impose its own limit or produce reasoning tokens before its answer. The revised trial cannot support a fixed-budget comparison against the capped Astra and Opus results. Keep one outcome per assignment. Never combine the better of two outputs.

## Find a running pilot

The organizer's computer sends requests to Modal and grades the predictions locally. Keep that computer awake and online until collection finishes. This workflow does not deploy a CellAnalogy runner to the Apps tab.

Select the workspace and environment used at launch, then look for names beginning with `ca-59-`. The seven shared models appear under [Model APIs](https://modal.com/model-apis) and the ten dedicated GPU services under [Endpoints](https://modal.com/endpoints). A stopped endpoint drops off the active list. A live endpoint confirms service availability. Check the local records for completed assignments and timeouts.

Both commands below are read-only. Set `profile` and `env_name` to the launch profile and environment for the second command.

```sh
.venv/bin/python -m evaluation.gateway.modal_pilot status sealed/alpha003-modal-open-output
modal endpoint list --profile "$profile" --env "$env_name"
```

Each model has 118 assignments. A lock records all outcomes, including failures. An `ok` response passed the format checks. Only the offline grader determines whether a pair passed the biological criteria. The client waits up to 900 seconds for a network read even when the output token limit is omitted.

## Organizer workflow

Use the alpha Python environment, a reviewed native preview stage and a fresh private folder. The [preparation command](../evaluation/gateway/modal_pilot.py) is offline and defaults to no release or spending approval.

```sh
stage=sealed/alpha003-modal-open-output
.venv/bin/python -m evaluation.gateway.modal_pilot prepare "$stage" \
  --source sealed/alpha003-paired-preview --profile "$profile" --environment "$env_name"
.venv/bin/python -m evaluation.gateway.modal_pilot status "$stage"
```

For an existing run, use only the status command. Verify the roster, profile, environment, final input, model revisions, permissions and pricing before a new launch. Record the authorization in the private approval file with both flags and its matching plan digest. Shared rates in the panel are dated estimates per million uncached input and output tokens. Dedicated charges depend on hardware and time, including startup. Reconcile both with the workspace invoice.

After approval use one authenticated [shared Model API](https://modal.com/docs/guide/model-apis) or [dedicated endpoint](https://modal.com/docs/guide/endpoints) per panel entry. Use the exact repository ID. Name the endpoint `ca-59-` followed by the panel key. In Modal CLI 1.7.1, shared models require `--shared`. For dedicated models use zero minimum containers, one maximum, no buffer and a 60-second scale-down window. Keep proxy credentials out of Git and logs.

The live command below **sends requests and can incur charges**. Set `MODAL_PROXY_TOKEN_ID` and `MODAL_PROXY_TOKEN_SECRET` for the approved environment only. Pass a single panel key as `slug`. The runner verifies the endpoint and model before the first measured request. Stop each temporary endpoint by its own ID after collection and remove any temporary credentials.

```sh
.venv/bin/python -m evaluation.gateway.modal_pilot run "$stage" "$slug" --live
```

The transport validates the first response path before dispatching the remaining assignments. It uses at most 12 concurrent shared requests or 24 dedicated requests per model. Rate rejections wait for backoff. Ambiguous transport failures count as misses. An interrupted reservation blocks repeat submission until reconciled. Never repair an invalid matrix or retry an answer for quality. Do not enable tools or pass previous completions to a later request.

## Offline scoring

With all 17 prediction locks in place, run the [grader](../evaluation/gateway/modal_grade.py) locally.

```sh
.venv/bin/python -m evaluation.gateway.modal_grade "$stage"
```

Keep the scorecard, request records, endpoint details and raw results private. For any publication, report validity, truncations, shared-input MMD², paired pass rates and actual usage separately by model and output policy.
