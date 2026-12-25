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

**By December 31, 2026**, reproduce the core index and test whether the paired grader can distinguish a generator that ignores C from genuine target cells. Work on data and evaluation in parallel. Review both outputs before requesting any model budget.

### 1. Biological coverage and generalization

**Why this comes first.** Lung accounts for **4,083 of 4,292 animal-to-human pairs**. Adipose contributes 152 and cortex 57. All 2,376 cross-assay pairs come from three people. A pooled average could mostly reflect lung performance and repeated measurements. [Squair et al.](https://www.nature.com/articles/s41467-021-25960-2) demonstrate the risks of ignoring biological replicates in single-cell analysis.

- [ ] **Audit the 22 directions.** Start with the [direction inventory](alpha/metadata/paired_core.csv) and [cell-type inventory](alpha/metadata/cell_types.csv). Check the mapping of both targets and the three anchors, tissue, study, chemistry and modality. Flag ambiguous cell-type matches, pooled donors, and any direction where site or chemistry changes with biology. Record decisions and reasons before looking at scores.
- [ ] **Trace every shared input.** Rebuild the private index twice. Check identical A/B within each pair, different C and D populations, donor and assay pairing, spare-cell exclusion, and zero hidden rows in visible inputs. The 101-task pilot shares **43 exact inputs affecting 62 core pairs** and 59 hidden row sets. Quantify sensitivity to that overlap and recheck donor eligibility after exclusions. Treat the core as retrospective development data.
- [ ] **Test transfer to a different tissue or cohort.** Adapt the [existing splits](evaluation/README.md#retrospective-generalization-splits) to whole pairs. Hold out lung, cortex and adipose in turn. Within lung, hold out one human cohort and its assigned mice. Group biological donors across roles, libraries and assays, including both marrow datasets. Show counts after each exclusion. Drop a comparison if either side falls below three jointly eligible donors and log why. Keep the separate [spleen holdout](docs/spleen.md) sealed.
- [ ] **Select for diversity before seeing results.** In a limited run, cover all three animal-to-human tissues and seven directions first. Add different target contrasts before repeating anchor combinations or rotating more donors. Compare the selected sample with the full inventory by tissue, direction, donor and target. Keep all required donor rotations together for each chosen template.

**Deliverable.** A reviewed table with one row per direction, mapping decisions, counts before and after exclusions, and a donor-overlap report. Commit aggregates and the reproducing command. Keep assignments and donor-level joins private.

### 2. Scoring, controls and model execution

**Why two checks matter.** A generator can ignore C and still produce realistic receiver cells. In the [first pilot design](docs/paired-pilot.md#what-we-checked-offline), independent draws from B matched the correct animal-to-human assignment 50.12% of the time but passed both checks on only 17.57%. Repeat the controls on the selected core before interpreting a model score. For a related example of why simple comparators matter, see [Ahlmann-Eltze et al.](https://www.nature.com/articles/s41592-025-02772-6) on perturbation prediction.

- [ ] **Implement the paired grader.** Join the two predictions to a pair by request digest. Compute all four generated-to-real MMD² distances using the same [B-derived bandwidth](evaluation/mmd.py). A pass requires two valid outputs, lower mean MMD² for the correct assignment than for the swapped one, and lower loss than the same seeded Resample B on **each** target. Ties within 10⁻¹² fail the joint pass. Test a perfect match, exchanged answers, identical answers, a one-target win, malformed output and a missing response.
- [ ] **Run the controls.** Compare fixed Resample B, two independent B draws, Poisson ABC and unused real target draws on the same roster. Shuffle anchor correspondence for methods that use it. Exchange forecasts for every method. Report assignment, both baseline wins, joint pass and reversed pass separately. Test [receiver swaps](alpha/donor_controls.py) before making any claim about personalization.
- [ ] **Build an offline replay.** One proposed policy is to generate once per distinct input, model revision, configuration and seed. Map that outcome, including any failure, to every linked pair. Across the core this would avoid 5,308 duplicate generations per model and seed. Verify that shuffled response order gives identical scores, a conflicting duplicate is rejected and a missing output fails every affected pair. Never reuse an earlier pilot answer as a fresh prediction.

**Deliverable.** A tested paired scorer, an aggregate control table and a replay report reconciling 15,804 inputs to all 10,556 pair outcomes. The existing [paired suite](evaluation/targets.py) matches original rotations. Add a separate core path and leave the [101-task launcher](evaluation/gateway/batch_pilot.py) pinned to its original requests. The human donor preview needs explicit gateway support, its own analysis label and the [aligned receiver panel](tools/reconstruct_pairs.py).

### 3. Joint review and decision to scale

**Pause before paid evaluation** if any hidden row reaches a worker, replay misses an assigned pair or the identical B forecasts earn a joint pass. In each planned transfer family, compare unused real draws with independent B draws and with exchanged real draws. If the real draws fail to beat either control on joint pass rate, inspect panel choice, label matching and donor coverage before scaling. Record weak directions alongside strong ones. Freeze the roster and rules before seeing model scores.

| Target | Decision and evidence |
|---|---|
| **Dec 25–31** | Review the coverage and replay reports together. Freeze the roster hash, prompt, model versions, output budget, failure rules, aggregation, seeds and costs. Keep the original pilot intact. |
| **Jan 1–7** | Quote the reconstructed preview of 24 animal → human, 23 human donor transfer and 12 cross-assay pairs. After data and spending approval, test one OpenAI and one Anthropic model first, 118 generations each. Lock outputs before grading. Separate refusals, truncations and invalid arrays from biological error. |
| **Jan 8–15** | Expand only after control separation, adequate coverage and a cost review. Prioritize animal → human across all three tissues. Compare feedback and blind selection at the same four-probe budget using the [eight-choice environment](evaluation/rehearsal/V2.md). Test improvement on hidden D. Reserve policy training for follow-up. |
| **Jan 16–19** | After method lock, collect approved confirmation outputs before viewing results. Report the three human receivers individually. This tests a new tissue and new donors within existing studies. |
| **Jan 20–26** | Reproduce tables from a clean checkout. Prepare an anonymous [TACoS Track 1 submission](https://tacos-workshop.github.io/cfp.html) for **January 27, 2027 AoE**. Document retrospective validation, uncertainty, AI assistance and the path to independent measurement. Verify author profiles and reviewing commitments early. |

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
