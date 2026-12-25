# CellAnalogy

**Can a model use a few anchor populations to generate the missing cells of a particular donor across species and assays?**

[Measured MMD² results](evaluation/results/mmd/README.md) · [Task atlas](alpha/metadata/README.md#task-atlas) · [Study decisions](docs/translation-study.md) · [Paired pilot plan](docs/paired-pilot.md) · [Evaluation protocol](evaluation/README.md) · [Spleen confirmation](docs/spleen.md) · [Feedback experiment](evaluation/rehearsal/V2.md) · [Frontier pilot](docs/frontier-pilot.md)

The strongest of five local baselines by raw MMD² ignored the requested cell type. Resampling the receiver anchors scored 0.3406 on the **7,894 animal-to-human episodes** eligible for a paired real-cell comparison. Another eight real cells scored 0.0658. No baseline established the 10% margin. Changing the query while holding both anchors constant reveals whether a model actually follows the requested type.

CellAnalogy tests conditional generation across species and measurement modalities. The [measured development alpha](alpha/README.md) contains **49,837 cells and nuclei** across lung, cortex, bone marrow, adipose tissue and prostate. It provides **24,190 tasks in 24 directions**. The same 554 source, receiver donor and target-type groups recur in many tasks. [Five local baselines](evaluation/results/mmd/README.md) have been scored. The [active frontier pilot](docs/frontier-pilot.md#openai-and-anthropic-pilot-estimates) compares six models on 101 tasks each.

The [benchmark assessment](alpha/metadata/README.md) reports **62 study donors and 79 cell-type labels**, including **54 targets**. For cross-species transfers into humans, 26 people supply 216 donor and target groups. The organizer has reserved another **2,429 spleen cells from three humans and three mice** from the same atlas studies, disjoint from development. Those 72 episodes remain unscored.

[Try a real A/B/C input](alpha/examples/mouse-to-lemur.json) · [Example attribution](alpha/README.md#sources-and-attribution) · [By source](alpha/metadata/sources.csv) · [By cell type](alpha/metadata/cell_types.csv) · [By donor](alpha/metadata/donors.csv) · [Release manifest](alpha/releases/alpha-003.json)

[Matched studies and exclusions](docs/matched-studies.md) · [Design variables and experiments](docs/design-space.md) · [Dataset audit](cross_species/README.md) · [Modality audit](cross_modality/README.md) · [Capacity by tissue](cross_species/capacity.csv) · [Donor eligibility code](cross_species/audit.py)

## A is to B as C is to D

| Population | Animal source | Human target donor |
|---|---|---|
| Three anchor cell types | **A** · 32 observed cells | **B** · 32 observed cells of the same types |
| A fourth cell type | **C** · 16 observed cells | **D** · Generate 8 profiles. Hide real profiles for scoring. |

Use one tissue and a single donor on each side within an episode. Split anchors 11/11/10. Every type, including each anchor, must have at least **three distinct donors per tested domain**. In the current screen the same three or more donors in each domain must individually meet all four quotas. Paired measurements, repeat libraries, extra cell draws and pooled samples cannot stand in for independent donors.

## How do we test few-shot transfer?

Use [the evaluation environment](evaluation/README.md) to give a frozen model three anchor correspondences and a query from a new cell type. A separate track lets a method fit on A and B before the organizer reveals C. Both tracks keep D private. The [scorecard](evaluation/results/mmd/README.md) tests population fidelity, responses to changes in C, and responses to a different donor in B.

```bash
# Requires the local measured alpha and alpha/requirements.txt
python -m evaluation run runs/pilot
python -m evaluation score runs/pilot
```

[Multi-turn pilot](evaluation/rehearsal/V2.md) · An agent probes four of eight rules on A/B and commits before seeing C. In 738 development episodes across three seeds, lower practice loss did not reliably translate into lower hidden loss. Donor-specific generation is relevant to future personalized medicine research. This benchmark cannot establish patient benefit or treatment response.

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
