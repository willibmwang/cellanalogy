# Cross-modality generation · bone marrow

A giver and receiver can denote two measurements of human cells. [Open Problems BMMC](https://proceedings.mlr.press/v176/lance22a.html) provides two datasets of paired measurements. Use each separately. Individual cells do not have all three modalities across these two datasets.

| Processed public file | Cells | Donors in file | Qualifying target labels | Templates | Donor–target groups |
|---|---:|---:|---:|---:|---:|
| [CITE-seq · RNA and surface proteins](https://openproblems-bio.s3.amazonaws.com/public/post_competition/openproblems_bmmc_cite_complete.h5ad) | 90,261 | 9 | 37 | 253,667 | 269 |
| [Multiome · RNA and chromatin accessibility](https://openproblems-bio.s3.amazonaws.com/public/post_competition/openproblems_bmmc_multiome_complete.h5ad) | 69,249 | 10 | 21 | 21,827 | 171 |

**Task.** A and B are the two measurements of the same 32 anchor cells. C consists of 16 target cells shown in the giver modality. Generate eight observations in the receiver modality. Score against eight different target cells from the same donor and batch. Keep the other measurement of C and both measurements of the hidden cells out of the model's view. If evaluating predictions for the very same cells instead, label that as a separate paired prediction task.

**Support.** Read the aggregated metadata in `bmmc_cite.csv` and `bmmc_multiome.csv`. The inputs are group sizes by batch, donor and author cell label, taken from the public H5AD observation tables on 24 December 2026. Each qualifying donor must supply 11/11/10 anchors and at least 24 distinct target cells in one batch. One shared allocation must work for three distinct donors. Repeated sites for one donor count once. Collapse allocation choices when counting templates. Donor–target groups count the union of donors across valid allocations. The reverse modality direction uses the same cells and does not double the inventory.

```bash
python3 cross_modality/audit.py
```

These are candidate counts from the supplied annotations. Fine labels can encode surface proteins directly. Suppress those names in model inputs, check for annotation leakage and rerun the screen with an independent coarser taxonomy. Keep a donor and all associated sites on one side of the split. Site generalization requires a new three-donor screen for each named site.
