# CellAnalogy

**[Live leaderboard ↗](https://willibmwang.github.io/cellanalogy/)** · **[Overleaf project ↗](https://www.overleaf.com/project/6b2e013e75e6ed117c8ce451)** (team access) · **[MTS Next Steps](https://github.com/willibmwang/cellanalogy?tab=contributing-ov-file#mts-next-steps)**

**CellAnalogy tests whether models can generate single-cell measurements across species, donors and assays.** Does observing an animal cell population help predict its counterpart in a human donor? Can RNA measurements reveal how a missing population would look on a surface-protein panel? We also test whether feedback on the observed populations improves predictions at fixed cost.

[How the task works](#a-is-to-b-as-c-is-to-d) · [Cross-modal translation](#how-do-we-translate-across-modalities) · [Pilot results](#most-recent-results-live) · [Manuscript](#manuscript) · [Core inventory](alpha/metadata/paired_core.csv) · [Reproduce the index](CONTRIBUTING.md#reproduce-the-index) · [Study decisions](docs/translation-study.md) · [Evaluation protocol](evaluation/README.md)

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

**Given mouse T cells, can a model generate T-cell profiles that resemble those of one particular human donor?** In the diagram, the model can compare B cells, natural killer cells and monocytes across both species. It must decide which differences between mouse and human also apply to T cells.

![The model sees 32 mouse anchor cells in A, 32 human anchor cells in B and 16 mouse T cells in C. It generates eight human T-cell profiles. Only the evaluator sees the eight real human T cells.](docs/figures/abcd.png)

The diagram shows one request. [Vector PDF](docs/figures/abcd.pdf) · [Editable source](tools/abcd.py)

| Population | Giver · where the target is observed | Receiver · where the target is missing |
|---|---|---|
| Three shared populations called **anchors** | **A** · 32 cells in blocks of 11, 11 and 10 | **B** · 32 cells in the same population order |
| One new population | **C** · 16 cells of a fourth type | The model generates eight profiles. The evaluator compares them with **D**, eight hidden real cells. |

Each **paired task** contains two independent requests with identical A and B. Only C changes. In one adipose tissue task, the anchors are macrophages, monocytes and endothelial cells. The first request supplies mouse adipocytes and the second supplies mouse preadipocytes. Can the model generate both populations for the same human donor?

The [model input](evaluation/protocol.py) includes tissue, species, assay, feature names and anchor block sizes. Cell-type labels, donor identifiers and D stay hidden. A frozen model receives A/B/C together. A fitted method learns from A/B alone and commits before seeing C. The target is unseen on the receiver side **within the task**. Pretraining exposure is unknown.

#### How do we translate across modalities?

Across species, A and B correspond by cell type. There is no individual human cell paired with a particular mouse cell. In [human bone marrow](https://proceedings.mlr.press/v176/lance22a.html), each row of A and the corresponding row of B measure **the same cell in two different ways**.

| Assay | Translation in both directions | [Pairs per direction](alpha/metadata/paired_core.csv) |
|---|---|---:|
| [CITE-seq](https://www.nature.com/articles/nmeth.4380) | RNA transcript counts ↔ antibody tag counts measuring surface proteins | 1,008 |
| Multiome | RNA transcript counts ↔ ATAC counts measuring accessibility of DNA regions | 180 |

**For example, predict surface proteins from RNA.** In one marrow task, A contains RNA profiles from 11 CD14+ monocytes, 11 natural killer cells and 10 transitional B cells. B contains the protein measurements for those same 32 cells. Now change only C.

| Request | RNA shown in C | What to generate using B’s protein panel |
|---|---|---|
| 1 | 16 activated CD4+ T cells | Eight activated CD4+ T-cell profiles |
| 2 | 16 naive CD4+ T cells | Eight naive CD4+ T-cell profiles |

The labels above are for the reader. **Neither CD4+ state appears in the anchors.** All cells in this task come from one donor and batch, but C and D contain different cells. The model predicts a fresh sample from the target population. There is no row-by-row answer key for C.

Both assays also run in reverse, with RNA as the output. [CITE-seq and Multiome](alpha/README.md#sampling-and-interpretation) sample different cells from the same three people, so the core excludes direct protein ↔ accessibility transfer.

[Task eligibility](docs/reconstructed-tasks.md#capacity-under-the-real-cell-eligibility-rule) requires at least three donors per side who each support all three anchors and both targets. Each target also needs eight unused receiver cells for real-cell comparisons.

#### What generalization gap must the model overcome?

**The missing piece is the combination of population and domain.** B shows how the receiver looks for other populations. C shows the target in the giver. The model must use the relationship between A and B to decide which differences in C should survive the transfer.

- **A perfect fit on the anchors can fail on a new cell type.** A relationship between RNA and protein counts that holds for monocytes, natural killer cells and B cells may change in T cells. Which differences between activated and naive T cells will still be detectable on this donor’s protein panel?
- **The columns change meaning.** A and C share 64 features. B, the generated profiles and D use the [receiver’s 64 features](alpha/export.py) in the same order. We select features from the anchors alone, so a marker specific to the target can be missing. Even for RNA → RNA, animal and human panels in the pilot shared a median of just 14 feature names after ignoring case.
- **The average cell can be misleading.** Suppose half the cells have counts (8, 0) for two markers and half have (0, 8). Generating (4, 4) in every row gets both means exactly right but invents co-expression in every cell. Eight generated cells must capture variation, and the eight real cells are themselves a small sample.

#### What does a passing score establish?

The evaluator compares each generated **8 × 64 matrix of nonnegative integer counts** with both hidden populations using [squared maximum mean discrepancy (MMD²)](evaluation/mmd.py). Lower values indicate closer agreement between sets of cells. Row order does not matter.

A [pair passes](docs/paired-batch.md#reading-the-scorecard) when both outputs are valid, the correct assignment has lower average MMD² than swapping them, and **each** prediction beats a fixed draw of eight cells from B. Identical predictions tie on the swap test and fail. We also compare that loss with the MMD² between two real samples of the same population.

**What the [pilot](leaderboard/results.json) showed.** GPT-6.3 Astra returned valid outputs for every request. It solved **21/23** human donor pairs, **8/24** animal → human pairs and **4/12** cross-assay pairs. Tissues, targets and feature alignment differ across groups, so these scores alone cannot isolate the effect of changing species or assay.

On the human donor tasks, both sides use the same genes in the same order. Simply copying the first eight cells of C solved [19/23 pairs](docs/paired-batch.md#offline-checks-on-the-selected-pairs) without looking at the receiver.

**Does the model learn something specific to this person?** That is the question for personalized medicine. The [planned donor test](docs/design-space.md#2-can-the-model-recognize-an-individual-through-unrelated-cells) keeps the giver, target and hidden reference fixed. We swap in another donor’s anchors and measure whether the prediction gets worse.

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

[Explore the interactive leaderboard](https://willibmwang.github.io/cellanalogy/) · [Download aggregate results](https://willibmwang.github.io/cellanalogy/results.json) · [Scoring rules](docs/paired-batch.md#reading-the-scorecard)

**December 25, 2026 · 19 models · 59 pairs per model · One trial.** GPT-6.3 Astra solved 33 pairs (55.93%), followed by Claude Opus 5.6 with 20 (33.90%). GPT-OSS 120B and Muse Spark Open 816B tied with 13 each (22.03%).

The leaderboard orders models by observed pass rate. Only Astra met the [ranking requirement](docs/paired-batch.md#reading-the-scorecard) of at least 95% valid outputs in every transfer direction. Astra and Opus had a 4,096-token output limit. The 17 Modal models used provider defaults.

<details>
<summary>How to update the leaderboard</summary>

Preview the [site](leaderboard/) at <http://localhost:8000/> with `python3 -m http.server 8000 --bind 127.0.0.1 --directory leaderboard`. A checkout includes the published aggregates.

On the organizer host, rebuild this pilot with `python3 -m tools.export_leaderboard` and verify it with `python3 -m tools.export_leaderboard --check`. Review [results.json](leaderboard/results.json) before committing. For a new trial or roster, update the [exporter](tools/export_leaderboard.py), [checks](tests/test_export_leaderboard.py), date and pilot summary together. [GitHub Pages](.github/workflows/leaderboard.yml) publishes only `leaderboard/` after changes there reach `main`. Keep all individual predictions and scorecards private.

</details>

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

## Reach Goals / Future Work

The first six tracks ask **what changes a model can generalize across**. CellAnalogy-Agent can run on top of any of them and asks a second question. **Can an AI co-scientist design a useful comparison, learn from the result and improve its prediction?**

| Track | Generalization challenge | Where it stands |
|---|---|---|
| **CellAnalogy-Species** | Mouse → human or rhesus macaque → human. Which features of a cell population transfer across species? | [Core tasks](alpha/metadata/paired_core.csv). Compare animal sources while holding the human receiver fixed. |
| **CellAnalogy-Modality** | RNA ↔ surface protein and RNA ↔ chromatin accessibility. Can relationships observed in the anchors predict a new cell state? | [Four marrow directions](#how-do-we-translate-across-modalities) in the core. |
| **CellAnalogy-Donor** | Individual → individual. Does the prediction fit the intended donor better than another person? | [Pilot control](docs/paired-batch.md#offline-checks-on-the-selected-pairs). Test specificity by [swapping receiver anchors](docs/design-space.md#2-can-the-model-recognize-an-individual-through-unrelated-cells). |
| **CellAnalogy-Tissue** | Tissue → tissue. Can the model predict how the same cell type changes between organs? | Proposed. The [spleen holdout](docs/spleen.md) tests species transfer within a new tissue. Here the giver and receiver would be different organs. |
| **CellAnalogy-Disease** | Healthy → diseased populations. Can changes observed in the anchors predict the disease-associated profile of a withheld cell type? | Proposed. Requires comparable groups matched on tissue, assay and other relevant donor characteristics. |
| **CellAnalogy-Perturbation** | Untreated → treated populations. Can the model predict the response of a cell type for which it sees only untreated cells? | Proposed. Requires measured controls and treated references under the same intervention conditions across cell types. |
| **CellAnalogy-Agent** | Can an agent use feedback over multiple turns to improve predictions on hidden cells at fixed cost? | [Scripted pilot](evaluation/rehearsal/V2.md) complete. [Model comparison](#cellanalogy-agent-and-ai-co-scientist-capabilities) planned. |

New biological tracks must meet the same [eligibility rules](docs/design-space.md). At least three distinct donors in each domain must jointly support all anchors and targets after filtering.

### CellAnalogy-Agent and AI co-scientist capabilities

**Can an agent tell when a better practice score is misleading?** A rule that ignores C and returns the same typical receiver cells for every query can achieve low average error. It will always tie on the [paired assignment test](#what-does-a-passing-score-establish). An AI co-scientist should be able to spot this risk, choose a comparison that exposes it and revise its method before seeing the answer.

The [scripted pilot](evaluation/rehearsal/V2.md) illustrates the challenge. Across 738 single-query tasks, practice MMD² improved from **0.45149 to 0.41784** between the first and fourth probes. On hidden cells, the feedback policy scored **0.34738** versus **0.34697** without feedback. Lower is better. We saw no clear improvement on hidden cells.

**The next experiment** tests one part of that capability with the existing eight prediction rules.

1. **Test a method.** Using A and B only, the agent chooses a rule. The environment holds out each anchor population in turn and reports how well the rule predicts it.
2. **Revise and commit.** The agent tries four distinct rules. Record its preferred rule after 1, 2 and 4 probes. Lock all choices before either target query C appears.
3. **Measure transfer.** Apply each chosen rule to both queries separately. Compare hidden MMD² and paired pass rate against the same model choosing without feedback under the same budget. D stays private throughout.

**The longer-term goal is to test experimental judgment.** Give the agent a limited budget to propose a hypothesis, choose a control and state what result would change its decision. For example, if it claims to capture donor biology, let it request a donor swap on practice data. Does it revise that claim when the swap makes no difference? Evaluate the decision against held-out evidence and report it separately from generation quality.
