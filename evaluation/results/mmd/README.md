# Can a model generate a missing cell population across biological domains?

**The strongest baseline by raw MMD² ignored the query.** On 8,764 animal-to-human tasks, drawing eight cells from the receiver anchors gave a mean MMD² of 0.3385. A simple model that chose an anchor using the query scored 0.4749. When the anchors stayed fixed and the requested type changed, only the second model could distinguish the two targets. A realistic distribution and a correct response to a biological change are separate properties.

These are retrospective development results from [alpha-003](../../../alpha/README.md). All five local methods returned valid outputs for every episode. No frontier models or experiments on new samples contributed to this report.

![Measured transfer, real-cell comparison and feedback controls](translation.png)

[Vector figure](translation.pdf) · [Editable source](../../figure.py) · [Release and table hashes](manifest.json)

**A** shows task counts before and after requiring eight spare real cells and rechecking three donors on both sides. **B** averages raw MMD² over directions within each transfer family. **C** uses identical eligible tasks for both points. Parentheses count receiver donors. Lung T uses Tabula Sapiens and V uses Travaglini. **D** shows 5,418 paired queries in 22 directions and 6,808 donor swaps in eight animal-to-human directions. Ties count half. **E–F** show scripted selection on 738 tasks and 70 paired supports respectively. Markers show means across three seeds, small dots show seeds, and lines connect observed budgets. The fixed nearest rule uses no feedback.

## What generalizes?

| Retrospective animal-to-human slice | Episodes | Resample B | Poisson ABC |
|---|---:|---:|---:|
| Lung | 5,395 | 0.3465 | 0.4782 |
| Middle temporal gyrus | 3,072 | 0.3944 | 0.5529 |
| Adipose | 288 | 0.2367 | 0.4051 |
| Prostate | 9 | 0.2962 | 0.3754 |
| Mouse to Tabula human lung, cohort split | 373 | 0.3024 | 0.4520 |
| Mouse to Travaglini human lung, cohort split | 489 | 0.3626 | 0.5330 |

The last two rows reuse lung tasks and cannot be added to the first four. Each split excludes test donors from the development complement in either role before checking templates. These estimators reset each episode. The table projects already collected outputs onto retrospective folds without fitting across episodes. In both human lung splits the cohort and assay chemistry change together. The [257 reverse-direction controls](lung.csv) fix animal B/D while changing the source study. The direction of the Poisson ABC difference changes between mouse and mouse lemur. Neither comparison isolates chemistry.

The four **cross-assay** directions come from three shared marrow donors. Resampling B gives MMD² of 0.4420 from protein to RNA, 0.4755 from RNA to protein, 0.1866 from accessibility to RNA and 0.1208 from RNA to accessibility. Native scales and sparsity matter. Interpret each direction alongside its own real-cell comparison.

[Overall](overall.csv) · [Families](families.csv) · [All directions](directions.csv) · [Split definitions and hashes](folds.csv) · [Retrospective slices](heldout.csv)

## How close are generated cells to real cells?

| Eligible population | All tasks | Eight spares | Three donors rechecked | Reference sets retained |
|---|---:|---:|---:|---:|
| All directions | 24,190 | 22,188 | 20,336 | 490 of 554 |
| Animal to human | 8,764 | 8,261 | 7,894 | 198 of 216 |

Among the 7,894 eligible animal-to-human tasks, resampling B scored **0.3406** against D, versus **0.0658** for another eight real cells against that same D. The nominal 10% threshold for these descriptive means is 0.0724. The formal comparison is within each direction. It uses equally weighted receiver donors and a paired difference, avoiding ratios when real-cell variation is small.

**No baseline established noninferiority.** Five directions had at least six eligible receivers, giving 25 model–direction tests. The other 95 comparisons are descriptive. The only animal-to-human direction with six or more receivers was mouse to human adipose (13). Its best baseline scored 0.2367 versus 0.0792 for real cells. The upper bound for the margin difference was +0.1684 after adjustment. Passing would require an upper bound below zero. A failed noninferiority test alone cannot establish inferiority or clinical equivalence.

[Eligibility counts](coverage.csv) · [Paired differences, intervals and leave-one-donor-out ranges](noninferiority.csv) · [Statistical protocol](../../README.md)

### A descriptive score out of 100

[The score table](percentage.csv) reports the weighted percentage of eligible attempts where generated MMD² is at most 1.10 times the mean real-redraw MMD² against the same D. An invalid prediction contributes zero. Average repeats within task, then tasks within receiver donor and target, targets within donor, donors within direction and directions equally. This is a descriptive summary of eight-cell draws. Even two real sets may fall outside the tolerance. The score is neither cell-level accuracy nor a statistical test. Raw MMD² remains the primary ranking on all tasks. The direction-level 10% inference above remains separate.

For example, Resample B clears the threshold on 191 of 20,336 eligible tasks (0.94% unweighted). Equal weighting of biological directions and donors gives **3.31/100**. Poisson ABC earns **0.97/100**. Run `python -m evaluation.percentage runs/mmd-full` to reproduce scores, or supply one or more compatible graded run directories for new systems. Report only on matching assignment sets with coverage shown. See [runtime scenarios](../../../docs/model-runtime.md) for the four proposed hosted systems.

## Do predictions use C and the receiver donor?

Resampling B tied every [paired target comparison](targets.csv). Poisson ABC earned 64.0% with 59.8% ties. Those ties reflect a coarse decision rule that often selects the same block for both queries. In the [donor swap](donor_swap.csv), Poisson ABC favored the correct B 64.2% of the time, and resampling B earned 59.2%. Technical variation alone can make the right donor easier to match. The donor diagnostic fixes one giver and the first receiver’s panel within an otherwise replicated template. Its results are conditional on that design.

The [five-seed controls](controls.csv) use the same 738 assignments under nested C sizes, masked and permuted features, and a B-only rule. [Seed-level results](controls_by_seed.csv) quantify sampling variation. On the 237 animal-to-human tasks, Poisson ABC scored 0.4646, 0.4602, 0.4553 and 0.4518 at 1, 4, 8 and 16 query cells. The B-only rule also changes the estimator. Feature permutation changes the seeded count draws, so a masking difference in the local comparator cannot establish dependence on names.

## Can feedback help?

The [four-probe experiment](../../rehearsal/V2.md) retained the same eight rules for every arm. Average practice scores improved. The hidden MMD² gain from distribution feedback relative to blind selection was −0.00041, with an exploratory receiver-donor interval of [−0.00675, 0.00573]. On the animal-to-human subset, feedback improved the blind score from 0.34318 to 0.33056. Resampling B scored 0.33041. Extra query feedback made the policy more responsive to C while worsening overall fidelity. The scripted study does not establish reliable improvement at fixed budget.

## Implications for personalized medicine

A future research tool should distinguish the requested population from other plausible populations and preserve variation specific to the recipient. A low unconditional error or a donor effect from depth and preparation is insufficient. The [spleen partition](../../../docs/spleen.md) reserves a tissue and study donors for confirmation after model selection. No outcomes from those 72 episodes enter this report. This benchmark measures eight cells on a selected feature panel. It does not predict patient outcomes, establish treatment effects or supply calibrated clinical confidence.
