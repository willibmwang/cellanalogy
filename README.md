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

**MTS 1 owns the environment and scoring code. MTS 2 owns task design and biological validity.** The paper leads with animal-to-human generalization. The secondary experiment asks whether feedback improves predictions at fixed cost.

| Owner | First pull request by Dec 27 | What to bring to the Dec 31 review |
|---|---|---|
| [MTS 1 · RL environment and evaluation](#mts-1-builds-the-environment-and-grader) | Paired grader with synthetic pass, fail and missing-output tests | Reproducible offline replay, control results and a trace showing what the agent saw at each turn |
| [MTS 2 · Biology and extensions](#mts-2-designs-biological-tasks-and-extensions) | Matched cortex comparisons with a biological rationale and donor checks | Reviewed task list, exclusions, coverage by direction and one new task proposal |

Start independently and **meet on Dec 29** for the [first joint check](#first-joint-check). The dates are proposed milestones. December work runs offline. The project lead reviews the final task list, scoring rules and budget before any paid run.

### MTS 1 builds the environment and grader

Build on the [existing multi-turn environment](evaluation/rehearsal/) and [isolation tests](tests/test_rehearsal_v2.py). Evaluate frozen agents in January. Reserve RL training for follow-up.

- [ ] **Grade one pair.** Start with the [existing pass criteria](tools/audit_paired_plan.py) and [MMD² implementation](evaluation/mmd.py). Test a perfect match, exchanged answers, identical answers, a win on only one target, malformed output and a missing response. Make these tests runnable without the private matrices.
- [ ] **Replay the reviewed tasks.** Join predictions to requests by digest. Start with the cortex example below, then reconcile all 15,804 distinct inputs to 10,556 core pairs. Return per-pair results privately and publish aggregate coverage, control scores and failure counts.
- [ ] **Adapt the [eight-choice environment](evaluation/rehearsal/V2.md#protocol) to the reviewed pairs.** Give the agent four distinct probes on A/B. Compare two conditions using the same tasks, seeds and budget. Both see A/B and action history. Only one sees practice scores. Commit to one tried rule before either C, then apply it separately to both queries. Keep D out of feedback. Log choices at probes 1, 2 and 4.

**Paper output.** Show how hidden MMD² and paired success change with feedback relative to blind selection and a fixed rule. Report completion and cost alongside gains. Improved practice loss alone is insufficient.

### MTS 2 designs biological tasks and extensions

Work in [alpha](alpha/), the [task builders](tools/reconstruct_pairs.py) and [biological comparison notes](docs/reconstructed-tasks.md#biological-comparisons-to-review). Choose comparisons before viewing model results.

- [ ] **Design the first matched comparison.** Ask whether changing the animal giver changes the prediction for the same human cortex sample. Write a matching script, review the six candidate label pairs and check donor replication. Publish the aggregate counts and exclusion reasons. Give MTS 1 the private mapping described below.
- [ ] **Review generalization across tissues and cohorts.** Audit the [22 directions](alpha/metadata/paired_core.csv) and [cell labels](alpha/metadata/cell_types.csv). Lung supplies 4,083 of 4,292 animal-to-human pairs. Protect cortex and adipose coverage by selecting across all three tissues and seven directions before adding more lung rotations. Adapt the [donor-disjoint splits](evaluation/README.md#retrospective-generalization-splits) to whole pairs.
- [ ] **Propose one new biological test.** Start with [naive and activated CD4 T cells](docs/reconstructed-tasks.md#marrow-cell-state-comparison) or propose a different comparison under matched anchors. Specify the hypothesis, what changes, what stays fixed, the control, eligible donors and what would weaken the claim. Use existing alpha studies only. Review [lung across cohorts and two-anchor prostate](docs/reconstructed-tasks.md#two-separate-extensions) as separate extensions.

**Paper output.** A table of eligible donors, target contrasts and exclusions by direction, plus an interpretation of which tissue, cohort or assay shifts the comparisons can isolate. Test [receiver swaps](alpha/donor_controls.py) before drawing conclusions about donor specificity.

### First joint check

The [cortex screen](docs/reconstructed-tasks.md#biological-comparisons-to-review) found **18 matched comparisons** across six target contrasts and three human donors. Each comparison uses two existing core pairs, one marmoset → human and one rhesus → human. This gives **36 pairs and 72 distinct requests** before biological review.

1. **MTS 2 → MTS 1.** Provide one private row per pair with `comparison_id`, `giver`, `split`, `first` and `second`. Use the [core index](#reproduce-the-index) request digests in target order. Supply the index checksum, expected counts and exclusions alongside the file.
2. **MTS 1 → MTS 2.** Replay local controls and return one private row per pair with validity, both target losses, assignment, baseline wins and joint pass. Account for every submitted pair, including failures. Keep all matching keys outside the worker.
3. **Review together.** Pick one comparison and trace it from the original rows to the two scores. MTS 2 verifies the human side stayed fixed. MTS 1 verifies each worker saw a single request and no D. Resolve discrepancies before expanding to the full core.

<details>
<summary>Acceptance checks for the December review</summary>

**MTS 1 checks scoring and replay**

- Use the same B-derived bandwidth for all four prediction-to-reference distances. Require two valid outputs, a lower mean MMD² for the correct assignment than for the swapped one, and lower loss than a single seeded Resample B draw on **each** target. All three improvements must exceed 10⁻¹².
- Compare fixed Resample B, independent B draws, Poisson ABC and unused real target draws on the same roster. Exchange forecasts and shuffle anchor correspondence where applicable. In the [first proposal](docs/paired-pilot.md#what-we-checked-offline), independent B draws matched 50.12% of animal-to-human assignments and passed 17.57% of pairs. Recompute these controls for the selected roster. [Ahlmann-Eltze et al.](https://www.nature.com/articles/s41592-025-02772-6) discuss simple baselines in a related prediction task.
- For direct generation, reuse a result only for an identical request, model revision, configuration and seed within the run. This would avoid 5,308 duplicate generations per model and seed. Shuffling response order must preserve scores. Reject conflicting duplicates and fail every pair linked to a missing prediction. Never import previous pilot answers.
- Add a separate path for the reconstructed pairs. The [existing paired suite](evaluation/targets.py) uses earlier rotations. Leave the [101-task launcher](evaluation/gateway/batch_pilot.py) unchanged. Before running the human donor preview, add gateway support, a separate analysis label and the [aligned receiver panel](tools/reconstruct_pairs.py).

**MTS 2 checks eligibility and interpretation**

- [Rebuild the index](#reproduce-the-index) twice. Check identical A/B within pairs, different target populations, correct assay pairing, spare-cell exclusion and no hidden rows in visible inputs. The earlier pilot shares 43 exact inputs affecting 62 pairs. It also shares 59 hidden row sets. Report sensitivity to that overlap.
- Require at least three distinct donors per side who each support all three anchors and both targets after exclusions. Keep all required donor rotations for each chosen template together. Check ambiguous labels, pooled donors and chemistry changes. Keep each donor in one split across roles, libraries and assays. Check for documented overlap across studies. Both marrow assays share three people. [Squair et al.](https://www.nature.com/articles/s41467-021-25960-2) discuss replication in single-cell analysis.
- Hold out lung, cortex and adipose in turn. Within lung, hold out one human cohort and its assigned mice. Report losses of eligibility and counts after each exclusion. Keep the [spleen confirmation set](docs/spleen.md) sealed through method selection.

</details>

### Joint review and decision to scale

**Pause before paid evaluation** if any hidden row reaches a worker, replay misses a pair or identical B forecasts earn a joint pass. Within each planned transfer family, unused real draws should beat independent B draws and exchanged real draws on joint pass rate. Investigate failures before scaling. Preserve weak directions in the report.

| Target | MTS 1 | MTS 2 |
|---|---|---|
| **Dec 31** | Freeze scorer, prompts, seeds, output limits, failure rules and cost estimate. | Freeze task list, split definitions, exclusions and reporting weights. |
| **Jan 1–7** | Quote the 59-pair preview. After data and budget approval, run one OpenAI and one Anthropic model, 118 generations each. Lock outputs before grading. | Verify the 24 animal → human, 23 human donor and 12 cross-assay pairs. Review coverage and distinguish invalid outputs from biological misses. |
| **Jan 8–15** | After a cost and coverage review, run approved comparisons and the fixed-budget feedback study. | Lead the tissue and cohort analysis. Keep extensions separate from the main score. |
| **Jan 16–19** | After method lock, collect authorized confirmation outputs before inspecting results. | Report the three human spleen receivers individually and describe the limits of confirmation within existing studies. |
| **Jan 20–26** | Reproduce scores and write the environment, controls and feedback results. | Reproduce counts and write the task design, generalization results and limitations. |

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
