# M1 cortex biological review

## Scope and evidence

This pre-scoring review covers the six candidate contrasts in the
[cortex comparison specification](reconstructed-tasks.md#cortex-giver-comparison).
The [MTG loader](../alpha/sources/mtg.py) uses a shared cross-species cluster
taxonomy. Shared labels support using the populations as candidates. The
taxonomy itself contributes prior alignment, and the public aggregate does
not establish equivalent subtype boundaries or sampling across the three
sources.

Run `python3 -m tools.mts_minjun_review` from the repository root to reproduce
the public screen. The checked-in metadata shows three target-eligible donors
for each of the seven target labels in each source. These are separate
per-label counts. The organizer run below verified joint support for
each of the six retained templates under the study's shared annotation.

## Contrast-specific hypotheses

Difficulty here refers to the paired assignment test. A baseline failure
alone does not establish that the model confused the two targets.

| Target contrast | Biological rationale and expected difficulty | Observation that would weaken the expectation |
|---|---|---|
| L2/3 IT_1 vs L5 IT_2 | Both are intratelencephalic excitatory neuronal groups associated with different cortical layers. Shared neuronal expression may make assignment harder. Check whether the layer and subtype definitions are comparable across sources. | Assignment margins are consistently as large as for the neuron–glia contrasts on the same human receivers. |
| L2/3 IT_1 vs Oligo_1 | An excitatory neuronal group and an oligodendrocyte group differ at the broad cell-class level. Expect easier assignment if the receiver panel preserves class markers. | The correct assignment often ties or loses even when held-out human samples are distinguishable on the same panel. |
| L2/3 IT_3 vs Sst_5 | An excitatory IT group and an SST inhibitory interneuron group share neuronal features. Expect more separation than between two IT groups if the panel preserves inhibitory and excitatory markers. Check subtype granularity within the SST group. | Assignment margins are no larger than for the two IT groups despite a separable human reference. |
| L5 IT_2 vs OPC_2 | An excitatory neuron and an oligodendrocyte precursor belong to different broad classes. Expect relatively easy assignment. Check for immature and mixed annotations near the OPC group. | The OPC contrast has small assignment margins across receivers despite clear separation between its real human references. |
| L5 IT_2 vs Oligo_1 | Holding the IT target fixed makes this a useful comparison with the OPC contrast. Expect broad neuron–glia separation. The relative difficulty of mature oligodendrocytes and OPCs will depend on the observed panel. | Either population is repeatedly confused with the other, even when the human references separate on the same panel. |
| L5 IT_2 vs Vip_2 | Both are neuronal groups, with IT excitatory and VIP inhibitory identities. Expect intermediate difficulty if the panel retains class markers. Verify that the VIP subtype is supported with comparable granularity across sources. | Assignment remains as weak as the IT–IT contrast despite adequate receiver-panel coverage of separating markers. |

## Organizer run and exclusion ledger

The organizer verified alpha-003 and rebuilt the Private Pair Index twice.
Both builds agreed with one another and with the published coverage table.
From the repository root, reproduce the run on the organizer machine with
`bash tools/mts_minjun_verify.sh`.

| Stage | Unit | Entering | Excluded | Retained |
|---|---|---:|---:|---:|
| Public target-label screen | Candidate contrast | 6 | 0 | 6 |
| Spare-cell eligibility | Source pair | 57 | 0 | 57 |
| Exact human receiver join | Source pair | 57 | 21 unmatched | 36 |
| Joint donor floor | Matched comparison | 18 | 0 | 18 |

The 57 source pairs comprise 24 marmoset pairs and 33 rhesus pairs. The 18
retained comparisons contain 36 source pairs and 72 distinct requests,
matching the pre-review expectation. All 21 unmatched source pairs came
from seven contrasts represented by one giver only in the selected index.
Every source pair for the six shared contrasts had an exact counterpart.

| Unmatched contrast | Giver represented in the index | Unmatched source pairs |
|---|---|---:|
| L2/3 IT_3 vs Lamp5_1 | Marmoset | 3 |
| L4 IT_1 vs OPC_2 | Rhesus | 3 |
| L5 IT_2 vs Vip_7 | Rhesus | 3 |
| L6 IT_1 vs Pvalb_4 | Rhesus | 3 |
| Lamp5_Lhx6_1 vs Vip_1 | Rhesus | 3 |
| Oligo_1 vs Vip_7 | Rhesus | 3 |
| Sst_7 vs Vip_8 | Marmoset | 3 |

The excluded contrasts lack an eligible counterpart in this index.
Their representation in the full source atlases is a separate question.

The matcher also writes an aggregate `contrast-review.json`. On the
organizer machine, reuse the first index from the verified two-build run.
Run `tools.mts_minjun_index` with that index and a fresh output directory,
then pass its `contrast-review.json` to
`python3 -m tools.mts_minjun_review --audit`. This prints per-contrast
source-pair counts, exclusions, exact joins and retained comparisons.
It also lists the ordered anchors and the number of distinct donors in each
retained template. An unmatched source pair receives one reason, the first
join condition that eliminates all remaining eligible opposite-species
candidates. This is a diagnostic of the join, not evidence of a biological cause.

The organizer reran the updated audit and confirmed that its private
mapping was byte-identical to the verified run. Each retained template
has three distinct donors per source and contributes three comparisons.

| Retained contrast | Ordered anchor labels | Marmoset / Rhesus / Human donors | Comparisons |
|---|---|---:|---:|
| L2/3 IT_1 vs L5 IT_2 | Sst_6, Vip_8, Sst_2 | 3 / 3 / 3 | 3 |
| L2/3 IT_1 vs Oligo_1 | Sst_2, Vip_8, L2/3 IT_3 | 3 / 3 / 3 | 3 |
| L2/3 IT_3 vs Sst_5 | Sncg_3, Sst_8, Sncg_2 | 3 / 3 / 3 | 3 |
| L5 IT_2 vs OPC_2 | Vip_2, Vip_8, Sst_6 | 3 / 3 / 3 | 3 |
| L5 IT_2 vs Oligo_1 | Sst_6, Vip_8, L2/3 IT_3 | 3 / 3 / 3 | 3 |
| L5 IT_2 vs Vip_2 | Vip_7, Vip_8, Sst_6 | 3 / 3 / 3 | 3 |

We retain these six contrasts for a comparison under the study's consensus
labels. Matching holds the human anchor rows, receiver panel and hidden
reference sets fixed across givers within each comparison. Anchor composition
varies across contrasts. For example, the two-IT contrast uses only Sst and
Vip groups as anchors, whereas both Oligo contrasts include an IT anchor.
Any difficulty difference across contrasts can reflect both the target
separation and the available anchor context.

The shared taxonomy supports matched evaluation at the study's annotation
level. Subtype equivalence across species, technical-stratum balance and
unrecorded donor aliases were not established by the join. Animal donors
also differ between conditions. Interpret the result as a comparison of
the two giver conditions in this roster. These reviews precede model
grading.

## Local pair inspection and annotation evidence

On the organizer machine, rerun `tools.mts_minjun_index` with
`--inspect-mapping` pointing to the verified `comparison.jsonl` and a fresh
output directory under `runs/`. Use the same verified index and any donor
aliases used for the original run. The inspection requires the rebuilt map
to agree with the supplied mapping. It writes `pairs.csv` with one row per
source pair and ordered, zero-based release row positions for A, B, C_X,
D_X, C_Y and D_Y. With `--include-counts`, it also writes
`pair-counts.jsonl` with one record per request, including its two feature
panels and the four count matrices. These files contain hidden D and are
organizer-only.

The separate `annotation-review.csv` reports the recorded consensus labels
and evidence for each retained template and source. In MTG, the release
batch field combines donor, dataset and original technical label. The
audit reports dataset/tech strata and batch counts without donor IDs.
Repeated use of a normalized donor across templates does not increase the
number of independent donors. The pinned alpha metadata do not contain a
dedicated mixed-cell or physical-pooling flag. For independent subtype
review, consult the original study's cluster definitions and markers. For
physical pooling and cross-study donor linkage, consult the original
specimen records or documented identity links. The MTG loader documents
overlap with GSE229169 and the limits of its batch field. Absence of an
explicit pooled label does not rule out physical pooling.

## Copy-C replication on the separate preview

| Control | Observed | Expected |
|---|---:|---:|
| First eight rows of C, aligned human pairs | 19/23 | 19/23 |
| Sampled C, equal weight per human pair | 81.35% | 81.35% |
| Sampled C, donor- and direction-balanced | 84.63% | 84.63% |
| Sampled C on aligned human pairs and independent B elsewhere, equal weight per pair | 42.44% | 42.44% |

The preview contains 59 pairs. On the 23 aligned human pairs, a rule that
never reads receiver anchors B still passed 19 pairs. Pair success alone
therefore does not establish adaptation to the intended receiver. The 100
sampling repetitions quantify variation from drawing cells within the same
pairs. They do not add independent donors.
