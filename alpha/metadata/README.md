# How much does CellAnalogy test?

**Alpha-003 supports a pilot of cross-species and cross-modality generation.** It can test whether predictions change appropriately when we change one part of the input. The current data cannot establish performance on unseen people. All observations are development data and we have already inspected the reference distributions.

[Species](species.csv) · [Sources](sources.csv) · [Cell types](cell_types.csv) · [Donors](donors.csv) · [Human receiver templates](human_receiver_templates.csv) · [Summary](summary.json)

## Task atlas

The [paired core inventory](paired_core.csv) covers **10,556 paired tasks** from this atlas. The [current plan](../../README.md#ankh-labs-mts-next-steps) explains what to verify before scoring. Each paired task holds the anchors fixed and changes the query. The final column below describes the smaller 59-pair pilot proposal.

**Lung and cortex account for 20,596 of 24,190 development episodes (85.1%).** The 101 single-query pilot tasks come from this pool. The paired counts reuse these data and should be reported separately.

| Tissue | Directions | Templates | Episodes | Of these, animal → human | Completed pilot per model | Proposed pairs |
|---|---:|---:|---:|---:|---:|---:|
| Lung | 10 | 2,132 | 11,380 | 5,395 | 48 | 29 |
| Cortex (middle temporal gyrus) | 6 | 3,072 | 9,216 | 3,072 | 18 | 12 |
| Bone marrow | 4 | 1,000 | 3,000 | 0 | 12 | 12 |
| Adipose | 2 | 88 | 576 | 288 | 17 | 6 |
| Prostate | 2 | 6 | 18 | 9 | 6 | 0 |
| **Total** | **24** | **6,298** | **24,190** | **8,764** | **101** | **59** |

- **Development.** Animal → human and the reverse each contribute 8,764 episodes. Another 3,662 transfer between animal species. All 3,000 cross-assay episodes come from three human marrow donors, with RNA ↔ protein and RNA ↔ chromatin accessibility. [Counts by direction](../releases/alpha-003.json)
- **Completed pilot.** Each of the six retained models received one template per direction across its donor rotations. The 101 tasks consist of 29 animal → human, 43 human → animal, 17 animal → animal and 12 cross-assay generations. [Pilot protocol](../../docs/frontier-pilot.md)
- **Proposed paired pilot.** The design has 24 animal → human, 23 human donor → human donor and 12 cross-assay pairs. Each model would generate 118 populations. Prostate has four shared labels, enough for three anchors and one target. A paired task needs a fifth label. [Selection and controls](../../docs/paired-pilot.md)
- **[Reconstructed core](../../docs/reconstructed-tasks.md).** Matching both targets before rotating donors expands the real-cell eligible pool from 123 to 228 distinct combinations of direction and target pair. The separate offline preview covers 20 target labels with the same 118 generations per model.
- **Separate confirmation.** The [spleen holdout](../../docs/spleen.md) contains 36 mouse → human and 36 reverse episodes. Those data remain unscored and outside the development counts.

## Who and what is represented?

| Species | Cells or nuclei | Study donors | Cell-type labels | Used as targets | Anchor only |
|---|---:|---:|---:|---:|---:|
| Human | 22,343 | 29 | 76 | 51 | 25 |
| Mouse | 12,439 | 23 | 27 | 21 | 6 |
| Mouse lemur | 3,299 | 4 | 13 | 10 | 3 |
| Marmoset | 4,771 | 3 | 36 | 17 | 19 |
| Rhesus macaque | 6,985 | 3 | 36 | 22 | 14 |
| **Combined, accounting for overlap** | **49,837** | **62** | **79** | **54** | **25** |

* **Donors.** The 13 matrices contain 65 donor entries. The two bone marrow assays sampled different cells from the same three site 1 people. We counted each person once using matching donor numbers and the [GSE194122 sample records](https://ftp.ncbi.nlm.nih.gov/geo/series/GSE194nnn/GSE194122/matrix/GSE194122_series_matrix.txt.gz). The [donor table](donors.csv) repeats their codes so both assays can be assigned to the same split. Codes are local to this build. Identities across unrelated studies cannot be resolved.
* **Labels.** The 79 distinct identifiers comprise 30 Cell Ontology IDs, 36 cortical consensus labels and 13 marrow annotations. The same identifier can occur in multiple species. Different vocabularies may describe overlapping cell populations. For each of the 204 source and label combinations, [cell_types.csv](cell_types.csv) separates donor coverage from the donors actually used for a hidden target. All 204 occur as anchors. Of 134 source and target combinations, 97 have exactly three receiver donors.
* **Eligibility.** In every directed template at least three different donors on **each** side can supply all four required types. Each donor must meet the 11/11/10 anchor quotas and the 16 context plus eight reserved target quota. In the paired assay track the same donor appears on both sides. [Verification code](../verify.py) checks the actual row assignments.

## Why 24,190 episodes do not give 24,190 independent tests

A template specifies giver, receiver, modalities, three ordered anchors and target. The alpha has 6,298 directed templates in 24 directions. Sampling donors produces 24,190 episodes, which use 11,788 distinct visible rows and 4,432 distinct hidden rows. The 554 sets of eight hidden cells each correspond to a source, donor and target. Median reuse is 40 episodes and the maximum is 168. Several targets come from each donor. A random episode split could put the same reference in both partitions.

The cross-species subset with human receivers has **8,764 episodes, 2,070 templates, 216 donor and target groups and 26 human donors**. The three additional people in the table contribute to the modality track. Of the 2,070 templates, 1,580 have exactly three human receivers. Only 16 support six or more humans, and **four** support six or more donors on both sides. These are mouse to human adipose transfers with six mice and 13 people. The same four types rotate through the target role, giving 52 human donor and target groups from just 13 people.

[Filter the template table](human_receiver_templates.csv) on both donor counts ≥6 to see the adipose subset. The four types are adipocytes, preadipocytes, endothelial cells and macrophages. Six is the arithmetic minimum for two disjoint groups of three per domain. Power depends on the effect size, donor variation and desired precision.

## What two real-data checks found

**Do eight hidden cells carry measurable donor information?** In [the repeatability check](reliability.csv), the correct donor was the closest match **67.8%** of the time on 64 genes, versus **25.3%** expected by chance. This rose to **75.4%** on all native genes. The test covers 198 of the 216 human donor and target groups with 50 eligible source and target combinations.

For each donor we sampled eight additional cells from the same source and target type, excluding every row ever used in A, B, C or D. A stratum needed at least three donors with eight spare cells each. We summed counts, took log1p of counts per 10,000 and compared cosine similarity to each donor's eight hidden cells. The query donor's first B panel was used for all candidates in the compact view. We split ties, averaged 25 redraws per donor and target, then averaged across groups. Chance is the corresponding mean of 1 divided by candidate count. Draws can overlap. These are same-sample comparisons and can capture preparation effects. They give neither a model score nor an upper bound on generation.

**Can a shortcut pick up the same donor?** In [the B-only check](anchor_check.csv), average expression across the correct donor's anchors was closer to D than a cyclically swapped donor's anchors **68.0%** of the time, with a mean cosine gain of just **0.0060**. This calculation ignores A and C. The donor signal alone says little about cross-species reasoning.

Only four groups in the original task index held the exact same A and C rows fixed across at least three human receivers. [The organizer control index](donor_controls.csv) makes 6,808 matched inputs across all 2,070 eligible templates by taking one giver per template, keeping A, C and the first B-selected panel fixed, and rotating the B/D donor. Every B has one matched and one swapped use. We pooled counts over the 32 B rows, normalized as above, compared with the same D in both arms, and counted ties as half a win. We averaged within donor and target, then equally over targets per donor, then over donors. The panel is asymmetric because the first receiver selected it. Check sensitivity to panel choice and technical covariates before interpreting an effect. These recombinations add no donors or independent references.

Use [cases()](../donor_controls.py) to construct these inputs. The original episode IDs identify cell selections. Their original exported predictions cannot be reused because A, C and the panel can change. Pass only the returned worker input to an isolated model. Cache each matched prediction by its matched_bd key, then use the prediction keyed by swapped_b against the same private reference for the negative control.

## Lessons from related benchmarks

| Benchmark | What it measures | Design choice for CellAnalogy |
|---|---|---|
| [DrugDiscoveryBench](https://github.com/scaleapi/DrugDiscoveryBench), Akyürek et al., Figure 2 and Table 1 | 82 expert-authored tasks across seven capabilities, with 920 rubric criteria, second review, solvability checks and independent quality control | Have a second reviewer check each task family, annotation mapping and scoring rule. An authored workflow and a donor resampling are different units. |
| [Stack preprint](https://pmc.ncbi.nlm.nih.gov/articles/PMC12803207/), Figure 3G | Tests donor-specific prediction with disjoint prompt and query types across four human atlases | Closest precedent. Compare with DonorMean, a simple shift learned from shared types. Test what cross-species examples add beyond the receiver context. |
| [Open Problems perturbation challenge](https://papers.neurips.cc/paper_files/paper/2024/hash/24c4d51f3ef48dd2dbab78243ecb26a1-Abstract-Datasets_and_Benchmarks_Track.html) | [146 compounds and three donors](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE279945), with generalization across cell types | Name the held-out variable in every result. Three donors can support a test of a different variable while leaving population uncertainty high. |
| [NeurIPS multimodal challenge](https://datasets-benchmarks-proceedings.neurips.cc/paper_files/paper/2021/file/158f3069a435b314a80bdcb024f8e422-Paper-round2.pdf#page=6) | Four bone marrow sites with a shared donor, allowing separate tests of site and donor effects | Our two assays cover site 1 only. Additional sites could separate assay effects from biological variation. Count a repeat donor only once. |
| [Arc Virtual Cell Challenge 2026](https://arcinstitute.org/news/virtual-cell-challenge-2026-wrap-up) | 300 perturbations in three held-out cell lines, with 400 predicted cells per condition and scoring relative to a mean and an experimental replicate | Calibrate against real-cell variability and simple predictors. Eight reference cells favor pooled expression and coarse distributional summaries. |

## Recommended evaluation

1. **Start with the adipose pilot.** Rotate whole donor groups through development folds while keeping at least three supporting donors per side in each fold. Exclude held-out donors from tuning in every role, direction and assay. Keep all references private during a run. Reserve new donors or an independent study for final confirmation. Do not use these already inspected cells for a claim of prospective validation.
2. **Separate target fidelity from donor specificity.** Score mean expression and detection rates against D. Test the same prediction against alternatives from the same source and type. Measure the gain over swapped B, B only, no B and a simple additive shift C + (B − A) on validated shared orthologs in comparable units. The two 64-feature panels have different column orders and may measure different genes. Score modality transfer separately. Eight observations cannot support an unrestricted 64-dimensional covariance estimate.
3. **Quantify ranking stability.** Repeat model draws, average dependent episodes within donor and target, give donors equal weight, and show each study and tissue separately. Recompute paired differences with whole donors resampled. Show leave-one-donor-out sensitivity in small cohorts. Estimate how many *additional donors* are needed from the between-donor variation and a prespecified meaningful score difference. For a new study, freeze the scoring protocol first.

## Reproduce

From the repository root, with the local combined data and [dependencies](../requirements.txt) installed, run the following commands.

```bash
python -m alpha.check --version alpha-003
python -m alpha.coverage
python -m alpha.reliability
```

The builder writes the coverage tables and donor controls to `datasets/combined/metadata/` on every build. The last command adds the two development diagnostics using seed 20261224. These inspect hidden data and should only run on development samples. The CSV and JSON files here mirror those results for alpha-003. Keep the organizer index and every reference away from model workers.
