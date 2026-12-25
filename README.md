# CellAnalogy

**Can a model use the same three anchor populations to predict two different missing cell types in a particular receiver?** CellAnalogy tests generalization across species and assays. Our primary question is whether animal measurements help a model predict a human donor's cells. Our secondary question is whether feedback on the anchors improves a scientific agent's predictions at fixed cost.

[A/B/C/D diagram](#a-is-to-b-as-c-is-to-d) · [Ankh Labs MTS next steps](#ankh-labs-mts-next-steps) · [Core inventory](alpha/metadata/paired_core.csv) · [Reproduce the index](#reproduce-the-index) · [Study decisions](docs/translation-study.md) · [Evaluation protocol](evaluation/README.md)

## Main benchmark

**10,556 paired development tasks** are indexed from the [alpha-003 release](alpha/releases/alpha-003.json). Each task contains two isolated generation requests on identical anchors. The same request can appear in several pairs. The [offline index builder](tools/paired_core.py) verified **15,804 distinct serialized inputs** across 21,112 slots. The paired model evaluation is pending.

| Transfer | Directions | Target contrasts | Paired tasks | Distinct inputs |
|---|---:|---:|---:|---:|
| **Animal → human** | **7** | **94** | **4,292** | **6,922** |
| Human → animal | 7 | 83 | 3,749 | 6,156 |
| Animal → animal | 4 | 27 | 139 | 278 |
| Cross-assay in human marrow | 4 | 24 | 2,376 | 2,448 |
| **Core total** | **22** | **228** | **10,556** | **15,804** |

A **contrast** is one transfer direction and one unordered pair of target labels. [Matching both targets before rotating donors](docs/reconstructed-tasks.md#capacity-under-the-real-cell-eligibility-rule) increased coverage from **123 to 228 contrasts** with the same cells. Choosing three anchors gives 2,509 templates. Rotating eligible donors yields the 10,556 pairs. The core covers 46 target labels and 52 study donors. It reuses 428 sets of eight hidden rows. Report donor counts alongside task counts.

### A is to B as C is to D

![The model sees 32 mouse anchor cells in A, 32 human anchor cells in B and 16 mouse T cells in C. It generates eight human T-cell profiles in D. Only the evaluator sees the eight real human T cells.](docs/figures/abcd.png)

The diagram illustrates **one request**. A paired task keeps A and B fixed and repeats the request with a different target cell type in C. The model sees each request in isolation. [Vector PDF](docs/figures/abcd.pdf) · [Editable source](tools/abcd.py)

For example, one adipose task uses macrophages, monocytes and endothelial cells as anchors. Given mouse adipocytes in one request and mouse preadipocytes in another, can the model predict both populations in the same human donor?

| One paired task | Giver | Receiver |
|---|---|---|
| Shared context | **A** · 32 cells across three anchor types | **B** · 32 cells of the same types |
| First independent request | **C₁** · 16 cells of a fourth type | Generate eight profiles for comparison with **D₁** |
| Second independent request | **C₂** · 16 cells of a fifth type | Generate eight profiles for comparison with **D₂** |

Split each anchor block 11/11/10. Both targets and all three anchors require at least three jointly eligible donors per side. Each D has eight held-out cells and at least eight additional unused cells for calibration. In cross-assay transfers A and B use paired measurements of the same cells. C and D are disjoint. [How pairs are reconstructed](docs/reconstructed-tasks.md)

A frozen model gets one A/B/C packet and returns an 8 × 64 matrix of nonnegative integer counts. Keep D, cell-type labels, donor identifiers, the other query and earlier predictions outside the model's context. A fitted method may learn from A/B only and must commit before C. These restrictions describe the episode. Pretraining exposure to public atlases is unknown.

### What belongs in each evaluation?

| Collection | Status and use |
|---|---|
| [Development atlas](alpha/metadata/README.md#task-atlas) | 49,837 cells and nuclei, 62 study donors, 79 cell-type labels and 24,190 single-query episodes across 24 directions. This is the source pool. |
| [Original frontier pilot](docs/frontier-pilot.md) | Completed for six retained models on 101 single-query tasks each. It contains no fixed-anchor target pairs. |
| [Reconstructed preview](docs/reconstructed-tasks.md#a-fixed-budget-candidate) | 59 offline pairs, 118 inputs. Includes 23 human donor controls outside the core. The [earlier proposal](docs/paired-pilot.md) has different selections and control estimates. |
| [Extensions](docs/reconstructed-tasks.md#two-separate-extensions) | Human lung across cohorts (9,762 possible rotations) and two-anchor prostate (18). Report separately. Chemistry changes with lung cohort, and prostate changes the anchor budget. |
| [Spleen confirmation](docs/spleen.md) | 36 mouse → human single-query episodes and 36 reverse episodes in previously unused donors. Keep sealed through method selection. |

These collections overlap or use different units. Their counts cannot be summed into a sample size. Previous [baseline results](evaluation/results/mmd/README.md) and [feedback experiments](evaluation/rehearsal/V2.md) describe earlier designs.

## Ankh Labs MTS next steps

**The paper leads with animal-to-human generalization across tissues and cohorts.** We also test transfer across assays and whether a frozen agent can improve its predictions with feedback at a fixed cost.

| Owner | Research question | Main figure |
|---|---|---|
| [Research lead](#research-lead) | How well do frontier models recover a missing cell population? | Model leaderboard with fidelity, paired success and uncertainty |
| [MTS 1 · Agentic environments](#mts-1-builds-the-agent-environment) | Does feedback improve performance on hidden cells as the agent gets more attempts? | Performance after 1, 2 and 4 probes, with and without feedback |
| [MTS 2 · Biological generalization](#mts-2-designs-biological-tasks-and-extensions) | Which biological differences can models recognize across domains, and where does transfer fail? | Generalization atlas by species, tissue, donor and assay |

**First pull requests by Dec 27.** Start independently with the three tasks below. Bring them together for the [Dec 29 offline check](#first-joint-check). Dates are proposed milestones. December work requires no provider calls.

| Owner | First pull request | Ready for review when |
|---|---|---|
| Research lead | Paired grader with synthetic predictions | Tests cover perfect, swapped, identical, one-target-only, malformed and missing answers. |
| MTS 1 | A replayable agent trajectory on synthetic A/B | A reviewer can reconstruct each observation, probe, practice score and final choice. Neither C nor D reaches the selector. |
| MTS 2 | Matched cortex comparison script and biological rationale | A reviewer can reproduce the donor counts, inspect label matches and explain every exclusion. |

### Research lead

- [ ] **Define success and implement scoring.** Own the [paired pass criteria](tools/audit_paired_plan.py), [MMD² grader](evaluation/mmd.py), controls and [reporting rules](#reporting-rules-to-freeze-before-the-paired-run). Freeze the metrics, weighting, failure handling and statistical comparisons before seeing model results.
- [ ] **Run the frontier comparison.** Select models, review the task list, set the budget and run approved evaluations. For direct generation, verify that 15,804 distinct inputs account for all 10,556 core pairs in offline replay. Lock predictions and agent decisions before grading against D.
- [ ] **Integrate the paper.** Coordinate ablations and donor-level uncertainty estimates. Combine the leaderboard, biological findings and feedback experiment. Explain what predicting a particular donor's cells could contribute to personalized medicine and what the retrospective data cannot establish.

### MTS 1 builds the agent environment

- [ ] **Adapt the [eight-choice environment](evaluation/rehearsal/V2.md#protocol) to reviewed pairs.** Give the selector four distinct A/B probes and one commitment. Choose a tried rule before either C appears. The host then applies that rule separately to both queries. Send the locked decision history to the research lead for private grading.
- [ ] **Test the value of feedback and extra computation.** Run the same frozen agent with and without practice scores on matched tasks, seeds and budgets. Both conditions show A/B and action history. Record the preferred rule after 1, 2 and 4 probes. Compare hidden MMD² and paired success against blind selection and a fixed rule. Report completion, tokens and cost alongside gains.
- [ ] **Look for reward hacking and shortcuts.** Extend the [isolation tests](tests/test_rehearsal_v2.py). Check whether agents favor rules that ignore C or copy B. Flag trajectories where practice improves but hidden performance worsens. Build a replay tool for future RL experiments that reconstructs each turn from private observations, actions and feedback.

**January scope.** Evaluate frozen agents. A claim that feedback helps requires improvement on hidden D at a matched budget. Policy training is a follow-up.

### MTS 2 designs biological tasks and extensions

- [ ] **Design matched experiments.** Begin with the [cortex giver comparison](docs/reconstructed-tasks.md#cortex-giver-comparison). Hold the human receiver fixed and change the source species. Review the six candidate target contrasts, verify the annotations and explain what else changes with the giver.
- [ ] **Define biological difficulty before scoring.** Propose a new task family using existing alpha studies. For example, compare [naive versus activated CD4 T cells](docs/reconstructed-tasks.md#marrow-cell-state-comparison) with a different cell-type contrast on the same anchors. Specify the hypothesis, control and evidence that would weaken it. Check the difficulty prediction empirically once scores are locked.
- [ ] **Build the generalization atlas.** Audit [22 directions](alpha/metadata/paired_core.csv) and [cell labels](alpha/metadata/cell_types.csv). Adapt [donor-disjoint splits](evaluation/README.md#retrospective-generalization-splits) to whole pairs. Cover all three animal-to-human tissues and seven directions before adding more lung rotations. Lung already supplies 4,083 of 4,292 animal-to-human pairs.
- [ ] **Explain biological failures.** Compare target assignment errors with failures to reproduce the receiver distribution. Inspect chemistry, annotation and donor confounds. Test [receiver swaps](alpha/donor_controls.py) before claiming donor specificity. Report [cross-cohort lung and two-anchor prostate](docs/reconstructed-tasks.md#two-separate-extensions) separately.

### First joint check

On **Dec 29**, trace one cortex comparison from the original rows through the agent's decision to the private score. The [candidate set](docs/reconstructed-tasks.md#cortex-giver-comparison) has **18 matched comparisons** across six target contrasts and three human receivers. Each uses one marmoset → human and one rhesus → human pair. That gives 36 pairs and 72 distinct direct-generation requests before biological review. Count agent turns separately.

1. **MTS 2 gives the research lead the private task list.** Include one row per pair with `comparison_id`, `giver`, `split`, `first` and `second`. Use the [core index](#reproduce-the-index) request digests in target order. Include the checksum, counts and exclusions.
2. **The research lead supplies A/B to the environment.** MTS 1 runs the blind and feedback conditions offline and returns locked choices and traces. Keep the private mapping, C and D out of the selector's observations.
3. **The research lead grades and returns results.** Replay local controls and committed rules. Account for every pair, including failures. MTS 1 checks whether better practice scores transfer to D. MTS 2 verifies that the human side stayed fixed and interprets the matched differences.

<details>
<summary>Acceptance checks for the December review</summary>

**Research lead checks scoring and replay**

- Use the same B-derived bandwidth for all four prediction-to-reference distances. Require two valid outputs, a lower mean MMD² for the correct assignment than for the swapped one, and lower loss than a single seeded Resample B draw on **each** target. All three improvements must exceed 10⁻¹².
- Compare fixed Resample B, independent B draws, Poisson ABC and unused real target draws on the same roster. Exchange forecasts and shuffle anchor correspondence where applicable. In the [first proposal](docs/paired-pilot.md#what-we-checked-offline), independent B draws matched 50.12% of animal-to-human assignments and passed 17.57% of pairs. Recompute these controls for the selected roster. [Ahlmann-Eltze et al.](https://www.nature.com/articles/s41592-025-02772-6) discuss simple baselines in a related prediction task.
- For direct generation, reuse a result only for an identical request, model revision, configuration and seed within the run. This would avoid 5,308 duplicate generations per model and seed. Shuffling response order must preserve scores. Reject conflicting duplicates and fail every pair linked to a missing prediction. Never import previous pilot answers.
- Add a separate path for the reconstructed pairs. The [existing paired suite](evaluation/targets.py) uses earlier rotations. Leave the [101-task launcher](evaluation/gateway/batch_pilot.py) unchanged. Before running the human donor preview, add gateway support, a separate analysis label and the [aligned receiver panel](tools/reconstruct_pairs.py).

**MTS 1 checks the environment**

- Replay the same decisions from the same seed. Reject duplicate probes, over-budget actions and commitments to an untried rule. Reset state between supports and conditions.
- Test that changing C or D leaves all pre-commitment observations unchanged. Verify that blind observations omit practice scores and that the private grader cannot feed results into a later turn.
- Compare changes in practice loss, hidden loss and assignment accuracy. Count selections of rules that ignore C. Separate a lower practice loss from evidence of better transfer.

**MTS 2 checks eligibility and interpretation**

- [Rebuild the index](#reproduce-the-index) twice. Check identical A/B within pairs, different target populations, correct assay pairing, spare-cell exclusion and no hidden rows in visible inputs. The earlier pilot shares 43 exact inputs affecting 62 pairs. It also shares 59 hidden row sets. Report sensitivity to that overlap.
- Require at least three distinct donors per side who each support all three anchors and both targets after exclusions. Keep all required donor rotations for each chosen template together. Check ambiguous labels, pooled donors and chemistry changes. Keep each donor in one split across roles, libraries and assays. Check for documented overlap across studies. Both marrow assays share three people. [Squair et al.](https://www.nature.com/articles/s41467-021-25960-2) discuss replication in single-cell analysis.
- Hold out lung, cortex and adipose in turn. Within lung, hold out one human cohort and its assigned mice. Report losses of eligibility and counts after each exclusion. Keep the [spleen confirmation set](docs/spleen.md) sealed through method selection.

</details>

### Joint review and decision to scale

**Pause before paid evaluation** if a worker sees hidden cells, replay loses an assigned pair, or identical B forecasts pass. Within each planned transfer family, unused real draws should beat independent B draws and exchanged real draws on joint pass rate. Investigate failures before scaling and report weak directions alongside strong ones.

| Target | Research lead | MTS 1 · Environments | MTS 2 · Biology |
|---|---|---|---|
| **Dec 31** | Freeze scoring, weights, model versions, prompts, failure rules and spending limits. | Deliver the tested environment, paired traces and shortcut audit. | Freeze task definitions, difficulty groups, donor splits and exclusions. |
| **Jan 1–7** | Quote the [59-pair preview](docs/reconstructed-tasks.md#a-fixed-budget-candidate). After data and budget approval, run one OpenAI and one Anthropic model, 118 generations each. | Verify reproducible decisions and estimate the separate feedback experiment's cost. | Verify the 24 animal → human, 23 human donor and 12 cross-assay pairs before launch. |
| **Jan 8–15** | Review cost and coverage. Run approved comparisons and ablations, then grade locked outputs. | Analyze feedback versus blind and fixed controls at each probe budget. | Analyze tissue, cohort, donor and assay differences. Review biological errors separately from invalid responses. |
| **Jan 16–19** | After method lock, collect authorized confirmation outputs before inspecting results. | Verify the frozen protocol and reproduce the improvement curves. | Report each of the three human spleen receivers and the limits of confirmation within existing studies. |
| **Jan 20–26** | Reproduce the leaderboard, integrate the paper and check every claim against the tables. | Write the environment, feedback and shortcut results. | Write the task design, generalization results and biological limitations. |

Prepare an anonymous [TACoS Track 1 submission](https://tacos-workshop.github.io/cfp.html) for **January 27, 2027 AoE**. Verify author profiles and reviewing commitments early. Document retrospective validation, AI assistance and the path to independent measurement.

### Reporting rules to freeze before the paired run

- **Fidelity first.** Rank valid predictions by raw MMD² against measured D. Lower is better. Count each distinct input once per model and seed for fidelity. Require at least 95% valid outputs in every contributing direction for an aggregate rank. Invalid predictions have no raw distance and fail their pair. Report unique-input coverage and pair coverage separately.
- **Paired success.** Report solved pairs out of all assigned pairs and a donor-balanced percentage. Average repeats within pair, then pairs within receiver donor and target contrast, contrasts within donor, donors within direction and directions within transfer family. Lead with animal → human. The preview's 50/25/25 weights include a human donor arm absent from the core. The 40–60% design goal applies to the preview. Publish results wherever they land.
- **Real-cell comparison.** Separately report how often loss falls within 10% of mean real-redraw loss against the same D, plus the [direction-level statistical test](evaluation/README.md#ranking-and-statistical-decisions). Keep the donor as the unit of uncertainty. Show leave-one-donor-out ranges and treat groups with three to five receivers as descriptive. No percentage is a calibrated probability of patient benefit.

### Reproduce the index

From a clean checkout, review the aggregate table with the standard library. With the [local development matrices](alpha/README.md#local-data-layout) and Python 3.11–3.13, build the private index in a fresh directory and compare its public counts.

```bash
# GitHub checkout alone
python3 -m unittest discover -s tests -p 'test_paired_core.py' -v

# Organizer machine with ../datasets/combined and a new output directory
python3 -m venv .venv
.venv/bin/python -m pip install -r alpha/requirements.txt
.venv/bin/python -m tools.paired_core --output runs/paired-core-review
diff -u alpha/metadata/paired_core.csv runs/paired-core-review/coverage.csv
.venv/bin/python -m unittest discover -s tests
```

The [index builder](tools/paired_core.py) makes no provider calls. Only `coverage.csv` is for publication. Keep `components.jsonl`, `pairs.jsonl`, the run manifest, measured data, keys and prediction logs on the organizer host. A worker receives one isolated input.

## Data and prior results

[Example A/B/C input](alpha/examples/mouse-to-lemur.json) · [Attribution](alpha/README.md#sources-and-attribution) · [By source](alpha/metadata/sources.csv) · [By cell type](alpha/metadata/cell_types.csv) · [By donor](alpha/metadata/donors.csv) · [Study exclusions](docs/matched-studies.md) · [Design variables](docs/design-space.md)

[Run the original single-query evaluation](evaluation/README.md#run-on-the-measured-alpha) · [Dataset audit](cross_species/README.md) · [Modality audit](cross_modality/README.md) · [Capacity by tissue](cross_species/capacity.csv) · [Donor eligibility code](cross_species/audit.py)

On the [earlier single-query evaluation](evaluation/results/mmd/README.md), resampling receiver anchors scored 0.3406 MMD² over the 7,894 eligible animal-to-human episodes. Another eight real cells averaged 0.0658. No baseline established the 10% margin. In the [scripted feedback study](evaluation/rehearsal/V2.md), better practice scores did not reliably improve hidden predictions. Both findings motivate the paired controls.

The longer-term question for personalized medicine is whether a model can recover variation specific to the receiver. A future test would compare a locked prediction against a separately acquired measurement of that donor and type. Current data cannot establish patient outcomes or treatment effects.

<details>
<summary>Earlier feasibility screens and reproduction commands</summary>

## Which designs are feasible in the larger studies?

The following counts use study metadata before the [alpha selection and quality filters](alpha/README.md). They describe candidates for future sampling. Only the measured release is ready to feed to models.

### Choose the giver and receiver

The [five-primate core](cross_species/five_primate_core.csv) supports all 20 directed transfers between human, chimpanzee, gorilla, rhesus macaque and marmoset. Each of 33 consensus cell types has at least 16 nuclei in every one of 20 donors. That gives **163,680 templates per direction** before sampling donors or cells. Hold the receiver, hidden target and anchor identities fixed while changing only the giver species.

[Compare directions](cross_species/directions.csv) · [Cohort and counting details](cross_species/README.md#a-balanced-panel-for-all-20-primate-directions)

### A matched lung comparison in the metadata

Hold the human cells and anchor allocation fixed. Change the source from mouse to mouse lemur. The mouse lemur is a primate. This example uses matching Cell Ontology labels across all three atlases.

| Anchor or target | Required animal cells | Required human cells |
|---|---:|---:|
| Natural killer cell | 11 | 11 |
| Vein endothelial cell | 11 | 11 |
| Pulmonary alveolar type 2 cell | 10 | 10 |
| CD8-positive alpha-beta T cell | 16 | 8 generated, at least 64 in the hidden reference pool |

After excluding potentially contaminated and mixed lemur cells, the alpha has no matched three-species lung template. It keeps the three pairwise comparisons separate. In the original metadata the complete example is supported by **3 mouse donors, 4 mouse lemur donors and 3 human donors**. A tempting alternative with B cells, NK cells and monocytes as anchors for a CD4 T-cell target only has enough cells in two lemurs. It is excluded.

## How to interpret the scale

The [matched motor cortex study](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE229169) alone supports 16,380 human donor and anchor configurations that can be attempted from either macaque or marmoset. There are 45 distinct human donor–target groups and only three human donors. Use repeated configurations to probe sensitivity to the supplied context. Estimate generalization across donors and studies. A metadata match still needs checks of cell annotations, orthology and assay comparability.

## Reproduce the feasibility screen

Python 3.10+ and the standard library suffice for the checked-in aggregate data.

```bash
python3 cross_species/audit.py
python3 cross_species/directions.py
python3 cross_modality/audit.py
python3 -m unittest discover -s tests -v
```

Use the full and B+C conditions to measure the added value of A on the same cases. The alpha supports real-cell calibration and controlled donor swaps. Small reference groups can support feasibility checks while giving noisy estimates of distributional fidelity.

**Scope.** Retrospective research benchmark under development. Human data are observational and the scientific task is population-level generation. Clinical conclusions and prospective validation are outside this screen. The [earlier evidence-revision pilot](docs/evidence-pilot.md) remains separate.

</details>
