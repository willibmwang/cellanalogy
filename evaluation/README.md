# Evaluating population generation

**Can a model predict which population belongs to C in this particular receiver?** We test three questions separately. How close are the predicted cells to the real population? If only C changes, do predictions move toward the new target? If only B changes, do predictions move toward the corresponding donor?

[Development results](results/README.md) · [Input contract](protocol.py) · [Controller](runner.py) · [Metrics](metrics.py) · [Target comparisons](targets.py) · [Donor controls](../alpha/donor_controls.py)

The [multi-turn development experiment](rehearsal/README.md) adds an optional sequence of A/B-only trials before commitment. It reports practice gains, private target performance and failures of the feedback signal separately.

## What counts as few-shot?

The model receives three examples of correspondence between **populations**. In cross-species episodes the rows in A and B are unpaired. They are grouped 11, 11 and 10 by matching anchor type. In the modality track the 32 anchors are measured in both assays and rows align. The 16 giver cells in C belong to a fourth type. The model sees **zero examples of that type in the receiver**. It returns eight new count profiles, each with 64 receiver features. The organizer holds back eight different real cells from that donor and type.

Use the term *few-shot transfer with a held-out receiver cell type*. A frozen pretrained model can learn from the prompt [without weight updates](https://arxiv.org/abs/2005.14165). No public-atlas benchmark can establish that an opaque model has never seen the underlying records. Report model version, pretraining disclosures, evaluation-time access and any uncertainty. For a stronger contamination test, use embargoed or newly collected donors after locking the protocol.

### Two separate tracks

| Phase | Frozen in-context model | Support-only fitting |
|---|---|---|
| Reset | Fresh session, fixed checkpoint and decoding settings | Fresh process and initial parameters for every episode |
| Support | Host constructs and hashes the A/B example portion of the prompt | A reviewed fit program receives A/B only and returns a JSON state. The host serializes and hashes it before fetching C |
| Query | One request containing A/B support followed by C. No gradient steps | A separate process receives only the committed state and C. No further fitting is permitted |
| Output | One JSON array in receiver column order | Same |
| Grade | The organizer replays the input hashes and scores against D after the run closes | Same |

A profile may appear in another development context. Never allow cross-episode memory, retrieval, model updates between episodes, retries based on grades or access to the combined data directory. Keep controls and labels private. An evaluation-time fit from scratch must also disclose any external initialization. Only a randomly initialized or explicitly untrained estimator can claim that **all** its training came from A/B.

The two phases constrain observable data flow. An arbitrary program could refit on C or read local files. A state hash cannot certify a remote model's history or its internal learning behavior. Use reviewed adapters and a fixed prediction function. The built-in comparators implement this split. A new temporary directory per phase is provided for convenience. **The local CLI runs trusted code with host permissions.** For untrusted submissions, a separate locked-down execution service is still required. Do not pass generated code directly to this CLI. Keep source data, network access, credentials and previous episodes out of the worker. A trusted broker can handle model API calls separately.

## Run on the measured alpha

Install [the alpha dependencies](../alpha/requirements.txt) and use the existing [combined folder](../alpha/README.md#local-data-layout). From the repository root, choose a fresh output directory for each prediction run. Estimates below refer to alpha-003.

```bash
python -m evaluation run runs/pilot
python -m evaluation score runs/pilot

python -m evaluation run runs/full --suite full
python -m evaluation score runs/full
python -m evaluation targets runs/full

python -m evaluation run runs/donor --suite donor
python -m evaluation score runs/donor
```

* **pilot** takes one deterministic whole template per direction with every supporting donor rotation. It contains 101 episodes across 24 directions and tests the interface.
* **full** covers 24,190 episodes. The extra target command uses already saved predictions. It makes no additional model calls.
* **donor** is a separate development diagnostic with 6,808 controlled inputs. It uses a common panel chosen on the first visible B of each template. That choice makes the panel asymmetric and can reveal another receiver's feature selection. Keep these results separate from the strict single-donor task.

The run manifest records the release, input checksums, model labels, settings, timestamps, program hashes and prediction digest. The private prediction ledger records support, state and query hashes, elapsed time, responses and errors. The grader writes episode, donor and direction tables. Preserve these files on the organizer host. The grader refuses changed prediction files, dataset drift and misaligned episode IDs. Digests detect accidental changes. They do not authenticate a malicious host.

### Connecting a model

Set `--name` to identify the checkpoint and settings. Place `--adapter` last and use absolute paths. The host appends a phase argument to the command and sends one JSON value over stdin. Return only JSON on stdout. The default timeout is 60 seconds per phase and the accepted response size is at most 1 MiB. Record the adapter revision, decoding parameters, provider seed if supported, budgets, costs and token usage in the experiment log. The built-in seed affects local comparators, not an external provider.

| Invocation | stdin | stdout |
|---|---|---|
| Frozen, `--phase predict` | `{"messages":[{"role":"system","content":"…"},{"role":"user","content":"…"}]}` | Raw 8 × 64 JSON matrix |
| Fitted, `--phase fit` | Support packet including A, B, block sizes, domain descriptions and output shape | A JSON object with the inference state |
| Fitted, `--phase generate` | `{"state":{…},"query":{"C":[…],"instruction":"…"}}` | Raw 8 × 64 JSON matrix |

These examples use the included local comparator to exercise both interfaces without a model service. Substitute a reviewed adapter for the command following `--adapter` when running a model. The only supported output is a matrix, with no grading feedback or second attempt.

```bash
python -m evaluation run runs/mock-frozen --frozen --name mock-copy \
  --visibility masked --c-cells 1 \
  --adapter "$(command -v python)" -I "$PWD/evaluation/worker.py" --method resample-b --seed 20261224
python -m evaluation score runs/mock-frozen

python -m evaluation run runs/mock-fitted --name mock-transfer \
  --adapter "$(command -v python)" -I "$PWD/evaluation/worker.py" --method poisson-abc --seed 20261224
python -m evaluation score runs/mock-fitted
```

### Change one condition per experiment

* `--c-cells 16`, `8`, `4` or `1` uses nested prefixes of the same C rows. Keep the same A/B fit, feature columns and hidden reference. C size is a query budget, distinct from the number of demonstrations.
* `--context b` omits A rows. The system still sees B and C. The giver panel was selected on visible A in the original episode. This comparison measures the added value of the A rows conditional on that panel.
* `--visibility masked` removes names, IDs, species, tissue and assay. It preserves modality, block information and the pairing flag. Columns are permuted separately for giver and receiver and consistently within each side. In the named version the domains may also have different features. Direct subtraction by column number is invalid.
* Use the same cases, model configuration and budget for each comparison. Test masking and reduced C separately before combining them. If every method fails, check whether the visible anchors actually distinguish the targets. Harder settings can remove the information needed to solve the task.

## Scorecard

**1. Fidelity of the generated population.** Validate exactly eight rows, 64 columns and nonnegative JSON integers up to 2³¹ − 1. Reject booleans, floats, out-of-range counts, wrappers and malformed responses. Timeouts and invalid answers lose the baseline comparisons and stay in the assigned denominator. Show validity beside raw losses on valid outputs. The grader never clips or repairs predictions.

The primary distance is empirical energy discrepancy. Let X be the eight predicted profiles and Y the eight real ones. Use Euclidean distance between log(1 + count) vectors divided by the square root of the feature count. Compute

```text
loss(X,Y) = 2 mean d(X,Y) − mean d(X,X) − mean d(Y,Y)
```

Each mean includes all 64 row pairs, including within-set diagonal zeros. Lower is better and permuting cells has no effect. There is no known one-to-one pairing of generated and real cells, even when A and B were paired. [scPerturb](https://pmc.ncbi.nlm.nih.gov/articles/PMC12220817/) motivates energy statistics on single-cell populations. Our transform and empirical estimator are specific to this pilot. The [multimodal challenge](https://proceedings.mlr.press/v176/lance22a/lance22a.pdf#page=5) illustrates the risk of trivial predictions on sparse accessibility measurements.

Also report RMSE of log-transformed feature means, detection-rate absolute error, within-set spread error, panel-depth error, unique and zero-row fractions and exact B-row matches. Flag copying for review. Sparse, quantized measurements can coincide naturally. Eight-cell empirical distances contain sampling noise. Where possible, compare another eight real cells of the same source, unit, donor and type with Y, using spare rows absent from every A/B/C/D. Compare `real_energy` with `energy_on_real_subset` on those same valid cases. This calibration is neither a ceiling nor an independent technical replicate.

**2. Does C identify the target?** Keep the exact support rows, panels and donors fixed. Use two different query types, yielding predictions P₁ and P₂ with real references D₁ and D₂. The paired gain is the average loss under exchanged references minus the average loss under correct references. Positive is better. A constant prediction ties. Each direction, anchor triple and target pair requires at least three jointly supporting donors per side. This diagnostic is conditional on the subset with two feasible targets.

**3. Does B identify the receiver?** Use the [matched controls](../alpha/metadata/README.md#what-two-real-data-checks-found) to fix A, C and both panels. Against a fixed D, subtract the loss with the right B from the loss with another eligible donor's B. Positive is better. Report valid pairs separately. Compare with B-only controls because lab, preparation and depth can produce a donor signal even when a model ignores C.

**Reporting.** For baseline and target comparisons, a win is 1, a tie within 10⁻¹² is ½ and a loss or invalid output is 0. Donor-swap scores use complete pairs with pair coverage shown. Average episodes inside each receiver donor and target, then targets within each donor, then donors within each direction. The target diagnostic uses target pairs instead of single targets. Show results by direction. Only dimensionless wins are averaged equally over directions in the summary. Never pool raw distances across assays. Do not award a single pass for producing the right shape.

Before making generalization claims, freeze the interface and grading rules, hold out entire donors across roles and assays, repeat stochastic runs and estimate paired differences with donor-level resampling. With three donors show individual results. Keep fresh study data for confirmation. There is no blind frontier-model ranking in this development release.

## Design sources

The supplied *Agent Benchmark Design and Environment Generation* guide (pp. 11, 18 and 22) informed the separation of roles, scripted checks and replay. [DrugDiscoveryBench](https://github.com/scaleapi/DrugDiscoveryBench) (sections 3–4) informed the stable task interface and separate answer collection. Here the evaluator compares predictions directly with measured counts. No language-model judge or web retrieval is required.
