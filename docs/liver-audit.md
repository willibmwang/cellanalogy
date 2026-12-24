# Liver Cell Atlas donor and assay check

**Defer the Guilliams liver comparisons.** The ex vivo 10x v3 whole-cell mouse arm has six libraries in the [GSE192740 sample sheet](https://ftp.ncbi.nlm.nih.gov/geo/series/GSE192nnn/GSE192740/suppl/GSE192740_sampleInfo_scRNAseq.tsv.gz). The titles of CS90, CS91, CS94, CS95, CS98 and CS99 all identify `Mouse_002`. Three sample numbers and two sorting fractions do not establish six mice.

We joined the [atlas authors' post-QC annotations](https://livercellatlas.org/download.html) for human, steady-state mouse and NAFLD mouse directly on `sample` = `characteristics: shortFileName`. We checked the human patient IDs, digestion method and barcode uniqueness in each retained library. A mouse number is local to a diet, time point and treatment group. The following counts are for the selected subsets.

| Species and subset | Chemistry | Matched libraries | Rows after QC | Individual codes | Codes with ≥10 rows in each of ≥4 types |
|---|---|---:|---:|---:|---:|
| Human ex vivo | v2 | 15 | 70,926 | 4 | 4 |
| Mouse standard diet, 12 weeks, ex vivo | v2 | 6 | 26,748 | 2 | 2 |
| Mouse standard diet, 24 weeks, ex vivo | v2 | 5 | 17,645 | 2 | 2 |
| Mouse Western diet, 24 weeks, ex vivo | v2 | 5 | 18,863 | 2 | 2 |
| Mouse PBS, ex vivo | v2 | 1 | 3,870 | 1 | 1 |
| Human ex vivo | v3 | 14 | 81,609 | 10 | 10 |
| Mouse healthy, ex vivo | v3 | 6 | 31,887 | 1 | 1 |
| Human nuclei | v3.1 | 7 | 11,024 | 4 | 2 |
| Mouse standard diet, 24 weeks, nuclei | v3.1 | 5 | 2,177 | 5 | 1 |

The final column is a necessary preliminary check. The full 11/11/10 anchors and 24-cell target rule yields **zero eligible templates** using exact author labels and three donors per side in each comparison.

* In the v2 whole-cell screen, 3,134 mouse rows marked `Ciseq13` did not match an exact GEO ID. We left them unassigned. Even pooling the two standard-diet time points and assuming all four week and mouse-code combinations independent yields zero exact-label templates. A provisional mapping of the two mouse monocyte and monocyte-derived labels onto the corresponding human label yields four hypothetical templates with cDC1, cDC2 and pDC populations. These would require validation of the label mapping, independent animals and the decision to mix time points.
* In the nuclei comparison, the five mouse libraries are CS182, CS184, CS188, CS189 and CS190. Only CS189 has four types with at least ten nuclei each. Human H30 has just two such types and H32 has none. H37 and H38 meet this preliminary check. We excluded CS171 because its GEO sample name indicates nuclei while its digestion, molecule and atlas annotations indicate whole cells. It also comes from H38, so including it would not rescue donor support.

Run `python -m alpha.sources.liver` from the repository root, adding `--offline` to reuse the four cached inputs. The [screen](../alpha/sources/liver.py) writes source checksums, per-unit label counts and the exploratory mixed-week calculation to `../datasets/sources/liver/provenance.json`. It stages no expression profiles.
