# CellAnalogy

**Can a model use the same three anchor populations to predict two different missing cell types in a particular receiver?** CellAnalogy tests generalization across species and assays. Our primary question is whether animal measurements help a model predict a human donor's cells. Our secondary question is whether feedback on the anchors improves a scientific agent's predictions at fixed cost.

[Most recent results (live)](#most-recent-results-live) · [A/B/C/D diagram](#a-is-to-b-as-c-is-to-d) · [Ankh Labs MTS next steps](#ankh-labs-mts-next-steps) · [Manuscript](#manuscript) · [Core inventory](alpha/metadata/paired_core.csv) · [Reproduce the index](#reproduce-the-index) · [Study decisions](docs/translation-study.md) · [Evaluation protocol](evaluation/README.md)

## Main benchmark

**10,556 paired development tasks** are indexed from the [alpha-003 release](alpha/releases/alpha-003.json). Each task contains two isolated generation requests on identical anchors. The same request can appear in several pairs. The [offline index builder](tools/paired_core.py) verified **15,804 distinct serialized inputs** across 21,112 slots. Evaluation of the full core is pending.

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
| [Reconstructed preview](docs/paired-batch.md) | Astra 6.3 and Opus 5.6 completed one development trial each on 59 pairs, including 23 human donor controls outside the core. The [scorecard](docs/paired-batch.md#reading-the-scorecard) reanalyzes the same 118 inputs per model. |
| [Modal open-weight pilot](docs/modal-pilot.md) | Seven shared models and ten dedicated models completed the same 59 pairs with provider-default output limits. |
| [Extensions](docs/reconstructed-tasks.md#two-separate-extensions) | Human lung across cohorts (9,762 possible rotations) and two-anchor prostate (18). Report separately. Chemistry changes with lung cohort, and prostate changes the anchor budget. |
| [Spleen confirmation](docs/spleen.md) | 36 mouse → human single-query episodes and 36 reverse episodes in previously unused donors. Keep sealed through method selection. |

These collections overlap or use different units. Their counts cannot be summed into a sample size. Previous [baseline results](evaluation/results/mmd/README.md) and [feedback experiments](evaluation/rehearsal/V2.md) describe earlier designs.

## Most recent results (live)

**December 25, 2026 · 19 models · 59 pairs per model · One trial.** GPT-6.3 Astra solved 33 pairs (55.93%), followed by Claude Opus 5.6 with 20 (33.90%). GPT-OSS 120B and Muse Spark Open 816B tied with 13 each (22.03%).

![CellAnalogy pilot results by pair pass rate, with valid outputs out of 118 and pairs solved out of 59 for each of the 19 models.](docs/figures/performance-comparison.png)

The chart orders models by observed pass rate. Only Astra met the [ranking requirement](docs/paired-batch.md#reading-the-scorecard) of at least 95% valid outputs in every transfer direction. Astra and Opus had a 4,096-token output limit. The 17 Modal models used provider defaults.

## Ankh Labs MTS next steps

**The [59-pair launcher and grader](docs/paired-batch.md) passed offline tests.** Anshul can review the provider payloads and failure handling. Minjun can reproduce the [control results](docs/paired-batch.md#offline-checks-on-the-selected-pairs). Copying C passed 84.63% of the human donor comparisons, so check donor sensitivity before interpreting this arm.

**First tasks and pull requests due December 29, 2026.** The next team meeting is **December 30, 2026**. See the [deliverables and meeting agenda](#first-joint-check).

**Anshul and Minjun own day-to-day execution and review each other’s work.** Will sets the research direction, approves major changes and spending, and signs off on the paper’s central claims.

| Owner | Responsibility | Deliverable |
|---|---|---|
| [Will · Research lead](#will) | Decide which questions the paper should answer and what the evidence supports. | Study priorities, budget decisions and final scientific sign-off |
| [Anshul · MTS 1](#anshul) | Build the agent environment and scoring software. Run the approved model comparisons. | Tested evaluator, locked outputs, feedback curves and methods section |
| [Minjun · MTS 2](#minjun) | Design biological tasks, grade locked outputs and lead the statistical analysis. | Reviewed task atlas, leaderboard, biological findings and results section |

### Will

The primary question is how well models generalize from animals to humans across tissues and cohorts. Assay transfer and the value of agent feedback at fixed cost are secondary questions.

Will decides whether to change the study scope or definition of success, approves the model panel and spending limits, and reviews the final claims about translation and personalized medicine. **Anshul and Minjun make routine decisions directly** within the agreed protocol. When a decision needs Will, bring a recommendation, the evidence behind it and the impact on cost or conclusions.

### Anshul

**Research question.** Does feedback help a frozen agent predict hidden cells as it gets more attempts?

- [ ] **Review the [paired grader](evaluation/paired_score.py) and [batch replay tests](tests/test_paired_batch.py).** Reproduce the preview with Minjun. Separately extend replay to the full core and verify that 15,804 distinct direct-generation inputs account for all 10,556 pairs, including failures.
- [ ] **Own the [eight-choice environment](evaluation/rehearsal/V2.md#protocol).** Give the selector four distinct probes on A/B and one commitment before either C appears. Apply the chosen rule separately to both queries. Extend the [isolation tests](tests/test_rehearsal_v2.py) and make each decision replayable from its observation, action and feedback.
- [ ] **Run the frontier evaluations.** Recommend model versions, estimate costs and prepare the prompts, seeds, output limits and failure rules. Run approved batches, reconcile usage and lock predictions, failures and agent decisions before grading. Keep the original 101-task pilot intact.
- [ ] **Analyze the feedback experiment.** Match tasks, seeds and probe budgets with and without practice scores. Use Minjun’s graded summaries to plot hidden MMD² and paired success after 1, 2 and 4 probes against blind and fixed controls. Report completion, tokens and cost. Investigate reward hacking, including cases where practice improves while hidden performance worsens.

**Paper contribution.** Produce the feedback figure and draft the environment, evaluation methods and agent results. Evaluate frozen agents in January. Keep policy training for follow-up.

### Minjun

**Research question.** Which biological differences can models recognize across domains, and where does transfer fail?

- [ ] **Design matched experiments.** Start with the [cortex giver comparison](docs/reconstructed-tasks.md#cortex-giver-comparison). Hold the human receiver fixed, change the source species and review the six candidate target contrasts. Build the private task list and document label matches, donor counts and exclusions.
- [ ] **Develop new tasks and predict difficulty.** Use existing alpha studies only. For example, compare [naive versus activated CD4 T cells](docs/reconstructed-tasks.md#marrow-cell-state-comparison) with a different cell-type contrast on the same anchors. Specify the hypothesis, control and expected difficulty before seeing scores. Keep [cross-cohort lung and two-anchor prostate](docs/reconstructed-tasks.md#two-separate-extensions) separate.
- [ ] **Own the generalization analysis.** Audit [22 directions](alpha/metadata/paired_core.csv) and [cell labels](alpha/metadata/cell_types.csv). Adapt [donor-disjoint splits](evaluation/README.md#retrospective-generalization-splits) to whole pairs. Cover all three animal-to-human tissues and seven directions before adding more lung rotations. Lung already supplies 4,083 of 4,292 animal-to-human pairs.
- [ ] **Grade and interpret results.** Verify the locked outputs and run Anshul’s scorer privately against D. Own the controls, [reporting rules](#reporting-rules-to-freeze-before-the-paired-run), donor-balanced statistics, uncertainty and sensitivity analyses. Distinguish invalid responses, target assignment errors and poor distributional fidelity. Check [receiver swaps](alpha/donor_controls.py) before claiming donor specificity.

**Paper contribution.** Produce the leaderboard and generalization atlas by species, tissue, donor and assay. Draft the task design, statistical analysis, biological results and limitations. Combine both drafts for Will’s scientific review.

### First joint check

**By Dec 29**, complete the first tasks and open both pull requests for review.

- [ ] **Anshul** submits an independent grader review, any additional regression tests and a replayable A/B trajectory.
- [ ] **Minjun** submits the cortex matching script, biological rationale and reproducible eligibility counts.

**At the Dec 30 team meeting**, Anshul and Minjun share their reviews of each other’s pull requests and walk Will through one [cortex comparison](docs/reconstructed-tasks.md#cortex-giver-comparison). December work runs offline.

The candidate set contains 18 matched comparisons across six target contrasts and three human receivers. Each uses one marmoset → human and one rhesus → human pair. That gives 36 pairs and 72 distinct direct-generation requests before biological review. Count agent turns separately.

1. **Minjun prepares the tasks.** Keep the private mapping on the organizer host with `comparison_id`, `giver`, `split`, `first` and `second` in target order. Give Anshul the [index](#reproduce-the-index) checksum, expected counts and a command that serves the selected inputs without exposing D.
2. **Anshul runs the offline comparison.** Run the blind and feedback conditions, then hand Minjun the locked outputs, failure log, decision traces and checksums. Keep the mapping, C and D out of the selector’s observations.
3. **Minjun grades and returns aggregate results.** Check the human side stayed fixed, run the controls and account for every pair. Give Anshul the results by condition and probe budget. Together, resolve any discrepancies before expanding the run.

<details>
<summary>Acceptance checks for the December review</summary>

**Anshul verifies scoring and replay**

- Test perfect matches, swapped answers, identical outputs, a win on only one target, malformed output and a missing response. Minjun independently checks the expected results.
- Use the same B-derived bandwidth for all four prediction-to-reference distances. Require two valid outputs, a lower mean MMD² for the correct assignment than for the swapped one, and lower loss than a single seeded Resample B draw on **each** target. All three improvements must exceed 10⁻¹².
- For direct generation, reuse a result only for an identical request, model revision, configuration and seed within the run. This would avoid 5,308 duplicate generations per model and seed. Shuffling response order must preserve scores. Reject conflicting duplicates and fail every pair linked to a missing prediction. Never import previous pilot answers.
- Use the [paired batch route](evaluation/gateway/paired_batch.py) for the reconstructed preview. Verify that the donor controls use the [aligned receiver panel](tools/reconstruct_pairs.py) and appear separately in reports. The [existing paired suite](evaluation/targets.py) uses earlier rotations. The [101-task launcher](evaluation/gateway/batch_pilot.py) remains pinned to its original inputs.

**Anshul checks the environment**

- Replay the same decisions from the same seed. Reject duplicate probes, over-budget actions and commitments to an untried rule. Reset state between supports and conditions.
- Test that changing C or D leaves all pre-commitment observations unchanged. Verify that blind observations omit practice scores and that the private grader cannot feed results into a later turn.
- Compare changes in practice loss, hidden loss and assignment accuracy. Count selections of rules that ignore C. Separate a lower practice loss from evidence of better transfer.

**Minjun verifies eligibility and interpretation**

- Compare fixed Resample B, independent B draws, Poisson ABC and unused real target draws on the same roster. Exchange forecasts and shuffle anchor correspondence where applicable. In the [first proposal](docs/paired-pilot.md#what-we-checked-offline), independent B draws matched 50.12% of animal-to-human assignments and passed 17.57% of pairs. Recompute these controls for the selected roster. [Ahlmann-Eltze et al.](https://www.nature.com/articles/s41592-025-02772-6) discuss simple baselines in a related prediction task.
- [Rebuild the index](#reproduce-the-index) twice. Check identical A/B within pairs, different target populations, correct assay pairing, spare-cell exclusion and no hidden rows in visible inputs. The earlier pilot shares 43 exact inputs affecting 62 pairs. It also shares 59 hidden row sets. Report sensitivity to that overlap.
- Require at least three distinct donors per side who each support all three anchors and both targets after exclusions. Keep all required donor rotations for each chosen template together. Check ambiguous labels, pooled donors and chemistry changes. Keep each donor in one split across roles, libraries and assays. Check for documented overlap across studies. Both marrow assays share three people. [Squair et al.](https://www.nature.com/articles/s41467-021-25960-2) discuss replication in single-cell analysis.
- Hold out lung, cortex and adipose in turn. Within lung, hold out one human cohort and its assigned mice. Report losses of eligibility and counts after each exclusion. Keep the [spleen confirmation set](docs/spleen.md) sealed through method selection.

</details>

### Joint review and decision to scale

**Pause before paid evaluation** if a worker sees hidden cells, replay loses an assigned pair, or identical B forecasts pass. Within each planned transfer family, unused real draws should beat independent B draws and exchanged real draws on joint pass rate. Investigate failures before scaling and report weak directions alongside strong ones.

| Proposed milestone | Anshul | Minjun |
|---|---|---|
| **Dec 31** | Deliver the tested scorer, offline replay, model recommendation and cost estimate. | Freeze task definitions, difficulty groups, donor splits, exclusions and analysis plan. Review the offline controls. |
| **Jan 1–7** | Reconcile the pilot and quote [three fresh trials](docs/paired-batch.md#prepare-on-the-organizer-host) at 354 generations per model. Run only after data and budget approval. | Review the 24 animal → human, 23 human donor and 12 cross-assay pairs. Check the failure counts, coverage and uncertainty in the pilot. |
| **Jan 8–15** | Run approved comparisons, ablations and the separately approved feedback study. Track cost and completion. | Grade locked runs and compare tissues, cohorts, donors and assays. Check whether observed difficulty matches predictions. |
| **Jan 16–19** | After method lock, collect authorized confirmation outputs before inspecting any results. Reproduce the feedback curves. | Report the three human spleen receivers individually. Describe the limits of confirmation within existing studies. |
| **Jan 20–26** | Reproduce the run records and figures. Finish the methods and agent results. | Reproduce the leaderboard and biological analyses. Assemble the anonymous draft and check claims against the tables. |

**Decisions for Will.** Anshul and Minjun bring one joint pilot recommendation on Dec 31, including the proposed model panel, cost ceiling and control results. Bring any expansion beyond the approved scope or budget back to Will. Deliver the completed draft for final scientific sign-off before the **January 27, 2027 AoE** [TACoS Track 1 deadline](https://tacos-workshop.github.io/cfp.html).

Anshul checks submission requirements and flags any author actions early. Minjun documents retrospective validation, AI assistance and the path to independent measurement in the draft.

### Reporting rules to freeze before the paired run

- **Primary pass rate.** Every assigned pair counts equally. Divide passes by all pair attempts across three fresh trials. Missing or invalid generations fail the pair. The December preview has one trial. Its [new scorecard](evaluation/paired_report.py) is a post hoc analysis. Preserve the original 50/25/25 report for comparison.
- **Donor-balanced pass rate.** Average repeats within pair, then pairs within receiver donor and target contrast, contrasts within donor, donors within direction and directions within transfer family. Weight families by their share of assigned pairs. Show animal → human separately. The preview has one target contrast per direction in each family. The full core reuses inputs and needs its own replay.
- **Distributional fidelity and coverage.** Rank valid predictions by raw MMD² against measured D. Lower is better. Report the mean over valid generations and the mean over inputs valid for all models in the same trial. Count each distinct input once per model and trial for fidelity. Require at least 95% valid outputs in every contributing direction for an aggregate rank. Show valid generations and complete pairs separately.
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

## Manuscript

The [TACoS manuscript](paper/iclr2027_tacos_workshop.tex) and [bibliography](paper/iclr2027_conference.bib) live in [paper/](paper/). The [sync helper](tools/sync-paper) maps this folder to the root of the Overleaf project. Sync is manual.

On a new clone, add the project's Git URL once with `git remote add overleaf <project-git-url>`. Use the URL from Overleaf's Git integration and keep credentials out of the URL. The original organizer checkout already has this remote.

| Goal | From the repository root |
|---|---|
| Compare the two copies | `./tools/sync-paper status` |
| Bring Overleaf edits to GitHub | Run `./tools/sync-paper pull`, review the merge, then push the current branch to GitHub as usual. |
| Send local manuscript edits to Overleaf | Commit the files under `paper/` separately, check status, then run `./tools/sync-paper push`. |

Start with a clean working tree. Resolve any merge conflicts before pushing. Only committed manuscript files and their Git history go to Overleaf. Keep private inputs, results and credentials out of the manuscript folder and commit messages.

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
