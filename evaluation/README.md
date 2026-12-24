# Evaluating population generation

**Can a model predict which population belongs to C in this particular receiver?** We test three questions separately. How close are the predicted cells to the real population? If only C changes, do predictions move toward the new target? If only B changes, do predictions move toward the corresponding donor?

[Development results](results/mmd/README.md) · [Input contract](protocol.py) · [Controller](runner.py) · [MMD²](mmd.py) · [Diagnostics](metrics.py) · [Target comparisons](targets.py) · [Donor controls](../alpha/donor_controls.py)

The [multi-turn development experiment](rehearsal/V2.md) adds an optional sequence of A/B-only trials before commitment. It reports practice gains, private target performance and failures of the feedback signal separately.

## What counts as few-shot?

The model receives three examples of correspondence between **populations**. In cross-species episodes the rows in A and B are unpaired. They are grouped 11, 11 and 10 by matching anchor type. In the modality track the 32 anchors are measured in both assays and rows align. The 16 giver cells in C belong to a fourth type. The model sees **zero examples of that type in the receiver**. It returns eight new count profiles, each with 64 receiver features. The organizer holds back eight different real cells from that donor and type.

Use the term *few-shot transfer with a held-out receiver cell type*. A frozen pretrained model can learn from the prompt [without weight updates](https://arxiv.org/abs/2005.14165). No public-atlas benchmark can establish that an opaque model has never seen the underlying records. Report model version, pretraining disclosures, evaluation-time access and any uncertainty. The [same-study spleen holdout](../docs/spleen.md) isolates development donors. Pretraining exposure remains unknown.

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

The CellAnalogy rename changed the alpha-003 matrix filename to `cellanalogy_alpha.h5ad`. The matrix, task index and model inputs are byte-identical. Each run records its actual canonical manifest digest. For comparisons and fold assignments, [release_id](protocol.py) associates the two exact development manifest digests with the same dataset. All other manifest changes retain distinct identities. The organizer still verifies each file against the current manifest.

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

The primary score is raw **MMD²** between the generated set X and measured D. Both sets use the same 64 receiver features and the same log(1 + count) transform. Let h be the median positive pairwise Euclidean distance in transformed B, or 1 when all B rows coincide. Average Gaussian kernels exp(−‖x−y‖² / (2s²)) for s = h/2, h, 2h. Freeze the bandwidth before evaluating the prediction. Lower is better.

```text
MMD² = mean k(X,X) + mean k(D,D) − 2 mean k(X,D)
```

All 64 pairs enter each mean, including within-set diagonals. No cell matching or reference normalization is used. The scorer records ascending midranks on **every** task with a valid output. Invalid answers have no raw score or rank. It also reports the signed off-diagonal U estimate, energy distance, feature mean, detection, spread and depth errors, diversity, zeros and B copies. Exact B matches are a diagnostic because sparse counts can coincide. The legacy energy comparison still uses a single extra real draw.

**Separate 10% test.** Find cells of the same source, unit, donor and target excluded from A/B/C/D across the entire release. Require ≥8 spare cells and recheck joint three-donor eligibility in both domains for each direction, anchor triple and target. Use up to 100 distinct sets of eight real cells without replacement inside each set. Compare each set against the same D with the same bandwidth. The comparison statistic is generated MMD² minus 1.10 times mean real MMD² on identical tasks. Draws can overlap with each other. They quantify sampling variability and never add donors. A donor swap intervention fixes a single giver, so this comparison is omitted there.

**2. Does C identify the target?** Keep the exact support rows, panels and donors fixed. Use two different query types, yielding predictions P₁ and P₂ with real references D₁ and D₂. The paired gain is the average loss under exchanged references minus the average loss under correct references. Positive is better. A constant prediction ties. Each direction, anchor triple and target pair requires at least three jointly supporting donors per side. This diagnostic is conditional on the subset with two feasible targets.

**3. Does B identify the receiver?** Use the [matched controls](../alpha/metadata/README.md#what-two-real-data-checks-found) to fix A, C and both panels. Against a fixed D, subtract the loss with the right B from the loss with another eligible donor's B. Positive is better. Report valid pairs separately. Compare with B-only controls because lab, preparation and depth can produce a donor signal even when a model ignores C.

**Reporting.** For baseline and target comparisons, a win is 1, a tie within 10⁻¹² is ½ and a loss or invalid output is 0. Donor-swap scores use complete pairs with pair coverage shown. Average episodes inside each receiver donor and target, then targets within each donor, then donors within each direction. The target diagnostic uses target pairs instead of single targets. Show results by direction. Report equally weighted directions within each transfer family. Also inspect every assay separately. An overall macro average describes this task mix only. Do not award a single pass for producing the right shape.

Before making generalization claims, freeze the interface and grading rules, hold out entire donors across roles and assays, repeat stochastic runs and estimate paired differences with donor-level resampling. With three donors show individual results. Keep the same-study spleen partition out of all development work. There is no blind frontier-model ranking in this development release.

## Design sources

The supplied *Agent Benchmark Design and Environment Generation* guide (pp. 11, 18 and 22) informed the separation of roles, scripted checks and replay. [DrugDiscoveryBench](https://github.com/scaleapi/DrugDiscoveryBench) (sections 3–4) informed the stable task interface and separate answer collection. Here the evaluator compares predictions directly with measured counts. No language-model judge or web retrieval is required.


## Retrospective generalization splits

```bash
python -m evaluation.splits runs/folds
python -m evaluation run runs/lung-test --suite test-lung
python -m evaluation score runs/lung-test
python -m evaluation run runs/paired --suite paired
python -m evaluation score runs/paired
python -m evaluation targets runs/paired
python -m evaluation.ablations runs/ablations
```

Use `pilot` for one complete template per direction, `balanced` for up to eight, `human` for every animal-to-human task, `full` for every direction, `paired` for C comparisons, and `donor` for the B intervention. Prefix a fold name in `runs/folds/folds.csv` with `dev-` or `test-` for either side. Assignment hashes include the release manifest. All roles and both bone marrow assays share donor exclusions. The lung cohort folds reserve half the mice and one entire human cohort. Their study and chemistry effects remain confounded. Each fold rechecks all joint quotas. Existing development results have been seen, so retrospective fold summaries do not establish prospective validity.

## Ranking and statistical decisions

Run `python -m evaluation.analysis runs/comparison runs/mmd-full` after scoring. Append additional graded run directories to compare systems or pool repeats. The join requires matching release, suite, visible context, C budget, feature visibility and task IDs. Keep distinct checkpoints and evaluation tracks under distinct model names. The comparison writes a private `task_ranks.csv.gz` plus aggregate tables.

1. Average valid repeats within each task. Rank generated versus hidden D by raw empirical MMD² with tied ranks averaged. Invalid outputs remain in coverage and have no distance or task rank. A method qualifies for an aggregate rank only with at least 95% validity in every contributing direction. The complete-case sensitivity uses tasks with all repeats valid across all systems. The worst-case sensitivity assigns invalid outputs the kernel bound of two.
2. For each direction, average tasks within receiver donor and target, then targets within donor and finally donors. Average directions equally for summaries. Report the animal-to-human family first, assay directions separately and other species directions for context. A macro score describes this choice of directions. Always inspect transfer-specific results.
3. For the real-cell comparison, average redraws per task, then take the paired difference generated − 1.10 × real. Use complete predictions on the eligible subset, recheck both donor quotas after missingness and mark incomplete comparisons. Apply the same averaging hierarchy to the differences. The margin is a prespecified research tolerance with no established clinical meaning.
4. Report leave-one-receiver-donor-out ranges. With three to five donors show descriptive results only. With six or more, bootstrap receiver-donor means 10,000 times within direction, sharing resample indices across comparable systems. Use the one-sided upper 95% percentile bound, with the tail probability divided by the number of testable system–direction comparisons in the joint analysis. Require the adjusted upper bound to be strictly negative. An interval crossing zero is inconclusive. Always analyze the complete planned group of models together. Receiver-only resampling conditions on the observed givers, studies and panels. Sparse donor groups and repeated hidden cells limit inference.

The 95% completion gate, six-donor inference minimum, kernel scales, redraw cap and multiplicity correction are implementation choices for this pilot. Review and freeze them before the first external evaluation. Signed U estimates and energy provide estimator sensitivity. Eight-sample distances are noisy and may reward low diversity. Inspect copying, detection, spread, target changes and donor swaps independently. An isolated low MMD² does not establish biological translation.

## Reproduce the development report

Use a fresh checkout or unused run names. The collection commands refuse to overwrite predictions. These are local operations on the existing data.

```bash
python -m alpha.check
python -m evaluation run runs/mmd-full --suite full
python -m evaluation score runs/mmd-full
python -m evaluation targets runs/mmd-full
python -m evaluation run runs/mmd-donor --suite donor
python -m evaluation score runs/mmd-donor
python -m evaluation.ablations runs/ablations
python -m evaluation.study
python -m evaluation.rehearsal.v2 collect runs/rehearsal-v2
python -m evaluation.rehearsal.v2 score runs/rehearsal-v2
python -m evaluation.figure --practice runs/rehearsal-v2 --out runs/figures
python -m evaluation.gateway --check-packets
python -m unittest discover -s tests -q
```

Rendering uses Matplotlib 3.8 or later in addition to `alpha/requirements.txt`. All direct results here reuse the original unmodified alpha-003 prediction logs. The grader replays the visible packet hashes before inspecting hidden counts. Run hashes include timings and gzip metadata, so fresh collection reproduces statistical outputs while file checksums identify specific ledgers. The [external comparison](../docs/frontier-pilot.md) requires independent spending and data-sharing approval.
