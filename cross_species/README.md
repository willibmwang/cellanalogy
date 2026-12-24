# Cross-species generation · feasibility screen

Can a model use 32 animal anchor cells, 32 human anchor cells from one donor and 16 animal target cells to generate eight profiles of the unseen human target cell type? The human reference profiles remain hidden. This is a **metadata screen**, with no expression or model results yet.

## Minimum support

Every anchor and the target must occur in at least **three distinct biological donors in every domain being compared**. We apply a stronger feasibility check. At least three donors in each species must individually be able to supply all four groups from the same tissue. A and C come from one source donor. B and the hidden reference come from one human donor. Donor sets in different species are unrelated.

Each unordered triple gets the same 11/11/10 allocation on both sides. No sharing cells across donors to fill a quota. The screen checks 16 animal target cells and at least 8 real human target cells per eligible donor. Larger reference floors leave the output size fixed at eight. The script chooses among valid allocations by human donor coverage, then minimum source coverage, then total support and fixed label order. Ignore random resampling and alternate allocations in the design count.

| Comparison | Templates | Designs | Human target groups | Human donors |
|---|---:|---:|---:|---:|
| Mouse lemur → human | 1,683 | 7,509 | 185 | 12 |
| Mouse → human | 1,855 | 6,848 | 117 | 8 |
| Matched mouse lemur and mouse → human | 45 | 215 | 62 | 7 |
| Matched macaque and marmoset → human motor cortex | 5,460 | 16,380 | 45 | 3 |

A template fixes the tissue, target type and three anchor types. A design also fixes the human donor. Multiple animal donors do not multiply designs. Matched rows require every species listed, with one allocation shared across all of them. The matched Tabula comparison overlaps the first two rows. Avoid summing them. A target group is one donor × tissue × target type. Several groups still share donors.

## Reproduce

From the repository root run `python3 cross_species/audit.py` with Python 3.10+. [capacity.csv](capacity.csv) includes tissue details and hidden-reference floors from 8 through 256. [group_counts.csv](group_counts.csv) contains counts by dataset, species, local sample number, tissue and cell type. Unit numbers are local to one dataset and species. [ontology.json](ontology.json) contains the human-readable label lookup.

## Sources · metadata accessed 24 December 2026

For the three Tabula releases we counted observations from the full CELLxGENE H5ADs, using the 10x 3′ assays only. Match exact UBERON tissue and CL cell-type identifiers. Exclude unspecified terms and pooled donor IDs containing a slash. The human assay uses v3 chemistry and animal assays use v2. Chemistry, annotation practice, age, health and study effects can mimic species differences. A shared ontology label is a candidate match requiring review.

- [Tabula Sapiens 2.0, Cell 2026](https://doi.org/10.1016/j.cell.2026.08.010) · [collection](https://cellxgene.cziscience.com/collections/e5f58829-1a66-40b5-a624-9046778e74f5) · version `1c88f927-bcbb-4bb1-9881-281842945a2d`
- [Tabula Microcebus, Nature 2025](https://doi.org/10.1038/s41586-025-09113-9) · [collection](https://cellxgene.cziscience.com/collections/a137437b-d284-4a27-b1e9-36958a8f92c1) · version `ada2175b-2339-46f5-a705-7d4c9b65609a`
- [Tabula Muris Senis, Nature 2020](https://doi.org/10.1038/s41586-020-2496-1) · [collection](https://cellxgene.cziscience.com/collections/0b9d8a04-bb9d-44da-aa27-705bb65b54eb) · version `4e0a8071-1b1d-49d0-a5ac-6f4f5c01e99f`
- [Zemke et al., Nature 2023](https://doi.org/10.1038/s41586-023-06819-6) · [GSE229169 filtered metadata](https://ftp.ncbi.nlm.nih.gov/geo/series/GSE229nnn/GSE229169/suppl/). Use the published subclass labels and primary libraries of three humans, three macaques and three marmosets. Exclude NeuN-enriched and repeat libraries. Mouse libraries in this study are pools and cannot count as individual donors. See the [study data guide](https://github.com/AllenInstitute/EnhancerBenchmark/blob/main/_pages/data.markdown).

The inventory is derived from public metadata. Retain study attribution and respect [CELLxGENE terms](https://cellxgene.cziscience.com/tos). No cell barcodes, raw counts of gene expression or donor demographics are included.
