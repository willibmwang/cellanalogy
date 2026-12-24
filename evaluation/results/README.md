# Historical energy results · alpha-003

Use the [current MMD² report](mmd/README.md) for all new evaluations. This archived scorecard uses the original energy discrepancy and preserves the previous analysis.

**Copying the receiver anchors is a strong shortcut.** On 24,190 episodes a simple rule using all three inputs beat copying B on population fidelity in just 23.2% of weighted comparisons. Yet that rule could respond to changes in the requested type when copying could only tie. A useful system needs both fidelity and sensitivity to the query.

[Full results by direction](full.csv) · [Paired target test](targets.csv) · [Matched donor controls](donors.csv) · [Protocol and commands](../README.md)

| Method | Fidelity wins vs resampling B | Fidelity wins vs Poisson B | Target matching | Correct donor vs swapped B |
|---|---:|---:|---:|---:|
| All zeros | 2.8% | 7.9% | 50.0% | 50.0% |
| Repeat the rounded B mean | 0.9% | 0.0% | 50.0% | 59.0% |
| Sample eight B rows | 50.0% | 94.0% | 50.0% | 58.4% |
| Independent Poisson draws from B | 6.0% | 50.0% | 50.0% | 58.8% |
| Select a B block using A and C, then draw Poisson counts | 23.2% | 57.9% | 64.2% | 62.8% |

These are weighted paired comparisons, with half credit for ties. A score of 50% can mean every comparison tied. All systems returned valid arrays. Raw errors and technical diagnostics are in the linked tables. Each column first weights donors equally inside its own directions, then gives each direction equal weight. The columns cover different subsets.

* **Population fidelity** covers all 24 directions. We scored 120,950 outputs from five scripted controls. 22,188 episodes per method had eight additional unused cells for comparison. On these episodes, independent sets of real cells from the same sample had lower average loss than copying B in all 24 directions. This is evidence of room for improvement under the metric.
* **Target matching** comprises 5,418 comparisons across 1,692 eligible anchor and target-pair templates in 22 directions. Both prostate directions lack five distinct types. Four controls ignore C and tie on every pair. The A/B/C method tied on 59.8% of weighted pairs. Its 64.2% score includes those ties at half credit. A change in C can move its prediction only when a different anchor block becomes closest.
* **Donor sensitivity** covers 6,808 matched inputs in eight animal-to-human directions with 26 receiver donors. B-only resampling received 58.4% against a cyclic donor swap. Even this method that ignores the giver can retain receiver-specific signals. Evidence for transfer also requires a gain over B-based controls and an appropriate response to C.

The A/B/C method fits the three A centroids and corresponding B feature means before seeing C. At query time it selects the closest centroid by Euclidean distance between log-transformed mean counts and draws eight profiles using the corresponding B means. This simple rule ignores dependence between features. An anchor type can be a poor proxy for the missing target. A model that improves on it still needs comparison against the resampling shortcut.

**Scope.** Named 64-feature panels, 16 C cells, seed 20261224, one development run. No frontier model was queried. The 24,190 episodes reuse 554 sets of hidden cells. Estimates are descriptive, with only three donors in many directions. The control panel and target-pair test were developed on this alpha. Do not use it as a blind test of new-donor performance.

To reproduce the tables, run the [full and donor commands](../README.md#run-on-the-measured-alpha). The tables here contain the respective by_direction files without the machine-specific elapsed_ms column, plus by_target_pair from the full run. No private row indices, donor IDs, predictions or reference counts are included.
