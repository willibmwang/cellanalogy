# Matching chemistry across species

The [alpha-003 manifest](../alpha/releases/alpha-003.json) adds five measured tables across three studies. We required the same three or more donors in each domain to support all four cell populations within a template. Library counts alone cannot establish replication. The data are public processed counts, and we kept the original feature IDs.

| Comparison | Assay and selection | Donors retained | New episodes, both directions |
|---|---|---:|---:|
| [Travaglini lung](https://doi.org/10.1038/s41586-020-2922-4) with Tabula Muris Senis | 10x 3′ v2 whole cells, lung only | 3 human donors, 14 mice | 3,454 |
| Same human source with Tabula Microcebus | 10x 3′ v2 whole cells, lung only | 3 human donors, 4 lemurs | 388 |
| [Emont white adipose tissue](https://doi.org/10.1038/s41586-022-04518-2) | 10x 3′ nuclei, human subcutaneous and mouse inguinal fat, chow only in mice | 13 human donors, 6 mice | 576 |
| [Joseph prostate](https://doi.org/10.1002/path.5751) | 10x 3′ v2 whole cells, normal donors, individual mice | 3 human donors, 3 mice | 18 |

The five new matrices contribute 11,851 retained rows. Another 320 existing Tabula animal rows now qualify for the expanded lung comparisons. The combined release stores each retained row once. These are development tasks and all four comparisons have remaining technical differences.

## A matched receiver experiment

The [257 task pairs](../alpha/releases/alpha-003-lung-controls.csv) hold animal B and hidden D rows fixed, including the exact order, while changing the human giver. There are 216 mouse and 41 mouse lemur pairs. The anchor types, quotas, target type and receiver panel stay fixed. One arm uses human Travaglini v2 and the other uses human Tabula Sapiens v3. The [pair selector](../alpha/controls.py) rechecks at least three donors for each human cohort and the animal cohort within each retained template. These are subsets of existing tasks.

Run each member in a fresh session. Compute the difference in scores within a pair, then aggregate by receiver donor and target. This tests sensitivity to the choice of human source. Donor identity, laboratory processing, enrichment and chemistry change together, so this cannot identify the causal effect of chemistry alone. Comparisons between species still use source-specific gene panels.

## What the source files changed

* **Lung.** The [10x collection](https://cellxgene.cziscience.com/collections/5d445965-6f1a-4b68-ba3a-b8f765155d3a) contains 60,993 lung and 4,669 blood cells. We removed the blood cells before sampling. Exact CL identifiers yield 245 human–mouse and 62 human–lemur templates. No template meets all quotas simultaneously in those three species. The atlas used multiple lung regions and enriched populations.
* **Adipose.** The [CELLxGENE release](https://cellxgene.cziscience.com/collections/fe0e718d-2ee9-42cc-894b-0b490f437dfd) labels the assay v3. The [study methods](https://personal.broadinstitute.org/ltsai/Emontetal_2022.pdf#page=10) specify v3.1. We excluded Drop-seq and high-fat-diet samples. Six normal-chow mice have inguinal observations in the selected depot. The species have different ambient RNA processing and the anatomical sites correspond at the depot level. Seeded windows limit coverage.
* **Prostate.** We checked the [human](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE172357) and [mouse](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE173096) records against the [count matrices](https://cellxgene.cziscience.com/collections/4b54248f-2165-477c-a027-dd55082e8818). Multiple zones from one human count once. The mouse pool and diseased human tissue are excluded. Digestion differed and one mouse sample had enrichment. Dendritic cells qualify only for the ten-cell anchor. This is a small stress test.
* **Liver.** The [Guilliams audit](liver-audit.md) yields no eligible templates in the matched groups tested. All six healthy mouse v3 ex vivo libraries share a single donor code. The v2 cohorts also fall short individually. The v3.1 nucleus comparison fails the within-donor cell quotas.
* **Smart-seq2 lung.** The [mouse plate study](https://cellxgene.cziscience.com/collections/0b9d8a04-bb9d-44da-aa27-705bb65b54eb) has 5,218 cells from 14 donors. Both candidate human subsets have three donors, with 2,893 cells in Tabula Sapiens and 8,657 lung cells in Travaglini. Neither pair supports a complete four-type template using exact CL matches.
* **Pancreatic islets.** The [Tritschler study](https://doi.org/10.1016/j.molmet.2022.101595) has five human donors, a single pig and pooled mice. Four shared labels alone cannot qualify it.
* **Skeletal muscle.** Keep the [Kedlian atlas](https://doi.org/10.1038/s43587-024-00613-3) for a separate anatomy-shift experiment. Human intercostal and mouse hindlimb muscle have different tissue identifiers.

From the repository root, run `python -m alpha.sources.screen` after staging Tabula to repeat the plate and metadata checks. Run `python -m alpha.sources.liver` for the liver screen. The [alpha guide](../alpha/README.md) covers the five added tables.
