# More cell-type comparisons from the same donors

**Indexed for alpha-003 development, December 25, 2026.** The [paired core](../alpha/metadata/paired_core.csv) contains 10,556 rotations with 15,804 distinct inputs. See [MTS Next Steps](../CONTRIBUTING.md#mts-next-steps) for the review and scoring plan. The smaller 59-pair preview remains a candidate. Reconstruction uses the existing [task atlas](../alpha/metadata/README.md#task-atlas) and preserves the original pilot and confirmation partition.

## What the first design missed

Suppose a mouse contributed both adipocyte and preadipocyte queries with the same three anchor types. In the original task list the first query may have been assigned to human donor 1 and the second to donor 2. Looking for a matching A/B pair *after* donor rotation can miss a valid comparison.

Instead, find the exact giver anchor rows shared by both targets. Independently find the exact receiver anchor rows shared by both targets. Keep the original A with its own C and B with its own D. Require at least three jointly eligible biological donors per side. Only then rotate donors, cycling the shorter list. For paired assays the input and output anchor measurements must still come from the same cells. The preview preserves the original 11/11/10 anchors, 16 query cells, eight hidden receiver cells and 64-feature panels selected from visible anchors.

A **contrast** counts one transfer direction and one unordered pair of target labels, irrespective of anchor choice or how often the donors rotate. A template fixes the three anchors too. A paired rotation uses a particular giver and receiver and involves two generations. Rotations can share component requests and hidden reference groups.

### Reading the [core inventory](../alpha/metadata/paired_core.csv)

Read one level at a time. The first row describes the complete core, followed by four transfer families and 22 individual directions. The builder recomputes distinct counts at each level. A donor or a set of hidden cells can occur in multiple directions.

| Columns | Unit |
|---|---|
| `pairs`, `input_slots`, `distinct_inputs` | Each pair has two slots. Count an identical serialized A/B/C request once across all slots to obtain the distinct count. |
| `supports`, `target_labels` | Distinct serialized A/B contexts and distinct target identifiers. A single context can support several target contrasts. |
| `study_donors`, `receiver_donors` | Individuals in either role and individuals in the receiver role. Both marrow assays share three individuals. |
| `hidden_row_sets` | Distinct eight-row reference groups. Context-dependent feature panels can differ for the same rows. |
| `pilot_inputs`, `pairs_with_pilot_input`, `pilot_hidden_row_sets` | Distinct inputs shared with the original 101-task pilot, pairs containing any such input, and distinct reference groups shared with that pilot. Reference reuse can occur even when inputs differ. |

## Capacity under the real-cell eligibility rule

Both receiver targets must each have eight extra cells outside every original A/B/C/D assignment. Recheck the three-donor minimum on each side after filtering. Counts come from the existing single-query templates in development.

| Transfer | Original contrasts | Reconstructed contrasts | New contrasts |
|---|---:|---:|---:|
| Animal → human, lung | 45 | 65 | 20 |
| Animal → human, cortex | 4 | 19 | 15 |
| Animal → human, adipose | 1 | 10 | 9 |
| **Animal → human subtotal** | **50** | **94** | **44** |
| Human → animal | 44 | 83 | 39 |
| Animal → animal | 5 | 27 | 22 |
| Cross-assay | 24 | 24 | 0 |
| **All original directions** | **123** | **228** | **105** |

With both targets eligible, the animal-to-human pool increases from 152 to 922 templates and 579 to 4,292 paired rotations. Sampling rotations uniformly would still draw 4,083 of 4,292 from lung. First allocate slots by tissue and direction, then choose different target pairs, then vary anchors and donors. Without requiring extra real cells, the corresponding animal-to-human comparison is 69 to 115 contrasts and 828 to 5,548 paired rotations.

## A fixed-budget candidate

The [offline builder](../tools/reconstruct_pairs.py) preserves the original proposal's direction budgets. It excludes the completed pilot's anchor triples within each direction. Within each tissue, it maximizes distinct target labels, breaking ties by distinct target pairs and a seeded digest. It then favors anchor types that have not yet been selected in that tissue. Selection uses metadata and row membership only. No predictions or expression distances enter the objective.

| Measure | First paired proposal | Reconstructed preview |
|---|---:|---:|
| Animal → human / human donor → human donor / cross-assay pairs | 24 / 23 / 12 | 24 / 23 / 12 |
| Generations per model | 118 | 118 |
| Distinct target labels | 17 | 20 |
| Distinct anchor labels | 25 | 29 |
| Distinct sets of eight hidden rows | 64 | 67 |
| Distinct receiver donors | 16 | 16 |
| Pairs with spare real cells for both targets after donor checks | 50 / 59 | 59 / 59 |

The 23 same-study human controls reuse the receiver B, D and feature panel from the animal-to-human comparisons. The giver is a different human from the same study. The [current scorecard](paired-batch.md#reading-the-scorecard) weights every assigned pair equally. The original grader also reports a historical summary weighted 50% animal-to-human, 25% donor-transfer and 25% assay. Its offline controls use this exact roster. The earlier control percentages apply only to the original proposal.

## Biological comparisons to review

These are candidate analyses of existing core pairs for [Minjun](../CONTRIBUTING.md#minjun). The counts below come from matching the [private core index](../CONTRIBUTING.md#reproduce-the-index) before reviewing annotation equivalence. They add no new donors or generations to the core. No model scores informed the matching.

### Cortex giver comparison

**Question.** For the same human donor and target types, how much do the predictions change when the source switches between marmoset and rhesus macaque?

1. Join each pair to its two components by the ordered `first` and `second` request digests. Restrict the receiver to `mtg_human`. Match `mtg_marmoset` to `mtg_rhesus` on the ordered anchor labels, exact human B rows, ordered target labels and the two human D row sets. Check equality of the 64 receiver features in order. Do not match on expression distances.
2. Check the study's consensus labels for both sources and the receiver. For each retained comparison, document possible annotation, donor or sampling differences. Verify that each contrast still has three distinct donors per species after exclusions.
3. Group the two existing pairs under one private comparison ID. For the [first joint check](../CONTRIBUTING.md#first-joint-check), Minjun keeps the mapping private and gives Anshul the roster checksum and counts. Anshul runs the approved tasks and locks the outputs. Minjun grades them and compares mean MMD² across the two targets and paired pass within each human receiver. Report the three receivers individually. Animal donors differ between conditions, so a difference cannot establish a causal effect of species.

The six candidate target contrasts are **L2/3 IT_1 vs L5 IT_2**, **L2/3 IT_1 vs Oligo_1**, **L2/3 IT_3 vs Sst_5**, **L5 IT_2 vs OPC_2**, **L5 IT_2 vs Oligo_1** and **L5 IT_2 vs Vip_2**. Each currently covers three marmosets, three rhesus macaques and the same three humans. The expected total is 18 matches across 36 pairs and 72 distinct requests. Document every change to these counts.

### Marrow cell state comparison

**Question.** Can the model distinguish the dataset's naive and activated CD4 T-cell labels as reliably as it distinguishes naive CD4 T cells from a different cell type?

Use the exact same naive CD4 request in two pairs with identical A/B rows and assay direction. In one pair the other target is activated CD4. In the other it is a CD14 monocyte for CITE-seq or a CD8 T cell for multiome. Compare assignment accuracy, joint pass and per-target MMD² within donor and direction. If a joint pass gap comes only from failing to beat Resample B, a cell-state recognition claim would be premature.

| Direction | Matched anchor templates | Donors per template | Matched comparisons |
|---|---:|---:|---:|
| RNA → protein | 35 | 3 | 105 |
| Protein → RNA | 35 | 3 | 105 |
| RNA → accessibility | 4 | 3 | 12 |
| Accessibility → RNA | 4 | 3 | 12 |

All four directions reuse the same three people. The assays sample different cells and the comparison type differs by assay. Review how the original labels were assigned before interpreting the contrast. Keep results descriptive and separate by direction.

### Proposing another task

In the pull request, give the biological question, the one variable to change, what stays matched, the negative control, the eligible donor counts on each side, and a result that would weaken the hypothesis. Include a command that rebuilds the aggregate counts and a list of exclusions with reasons. [Minjun](../CONTRIBUTING.md#minjun) reviews biological validity and statistical assumptions. [Anshul](../CONTRIBUTING.md#anshul) reviews agent observations, actions and scoring code. Bring changes to the study scope, definition of success or spending limits to [Will](../CONTRIBUTING.md#will).

## Two separate extensions

- **[Human lung across cohorts](../tools/audit_lung_bridge.py).** Matching exact Cell Ontology labels on already exposed context cells and existing hidden targets yields 15 eligible contrasts from Tabula Sapiens to Travaglini (3,270 rotations) and 34 in reverse (6,492 rotations). The screen enumerates anchor choices without the original template cap. Study and chemistry change together, and donor codes are study-local. Review annotation equivalence and possible overlap before use. These are feasibility counts only.
- **[Prostate with two anchors](../tools/prostate_pairs.py).** Four common labels allow two anchors plus two queries. Using ten cells per anchor gives three target pairs and nine donor rotations in each direction. For example, compare basal and luminal epithelial cells with the other two populations as anchors. All 18 rotations across directions have enough spare cells. Use a separate protocol because A and B each contain 20 cells and the standard panel builder assumes three blocks.

## Reproduction

Follow the [core index instructions](../CONTRIBUTING.md#reproduce-the-index) for all 10,556 pairs. For the preview and extensions below, run from the repository root with local alpha-003 development data. Choose a new private output directory for each invocation.

```sh
.venv/bin/python -m tools.reconstruct_pairs runs/diverse-preview
.venv/bin/python -m tools.audit_lung_bridge
.venv/bin/python -m tools.prostate_pairs
.venv/bin/python -m unittest discover -s tests
```

The first command writes the 59-row roster in `pairs.csv`, the eligible comparison inventory in `contrasts.csv` and the two matching methods by direction in `capacity.csv`. Its private `organizer.jsonl` contains row indices and input digests. Keep that file and the roster away from workers. The 118 entries in `preview.jsonl` contain the frozen instruction, support and a single query, ordered by input digest. Keep these files for offline inspection. The [dedicated paired launcher](paired-batch.md) regenerates the roster, verifies its digest and serializes the approved message format for all three arms. The original single-query pilot stays separate.
