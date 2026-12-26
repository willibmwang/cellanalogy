# Measured development alpha · alpha-003

The [spleen confirmation partition](../docs/spleen.md) adds 2,429 cells and 72 tasks under the same local combined folder. It is excluded from all development counts and the default model stream.

The [release manifest](releases/alpha-003.json) covers 49,837 measured cells and nuclei from 13 input tables. It includes 6,298 directed templates and 24,190 donor configurations, or episodes. The [type inventory](metadata/cell_types.csv) lists support separately for each source. A zero in `receiver_target_donors` means that type appears only as an anchor in that source.

The alpha includes **62 study donors, 79 cell-type labels and 54 target labels**. See [benchmark comparisons and real-cell checks](metadata/README.md), [species totals](metadata/species.csv), [source totals](metadata/sources.csv), [donor counts](metadata/donors.csv) and [human receiver templates](metadata/human_receiver_templates.csv).

| Tissue | Comparison in both directions | Retained rows | Directions | Episodes |
|---|---|---:|---:|---:|
| Lung | Pairwise among human, mouse and mouse lemur | 21,158 | 10 | 11,380 |
| Subcutaneous adipose tissue | Human ↔ chow-fed mouse | 7,661 | 2 | 576 |
| Prostate | Human ↔ mouse | 1,041 | 2 | 18 |
| Middle temporal gyrus | Pairwise among human, marmoset and rhesus macaque | 17,405 | 6 | 9,216 |
| Human bone marrow | RNA ↔ surface protein | 1,499 | 2 | 2,520 |
| Human bone marrow | RNA ↔ chromatin accessibility | 1,073 | 2 | 480 |

Each comparison requires at least **three distinct donors per side**, each supplying all four types. A and B contain 11, 11 and 10 cells of three anchor types. C contains 16 cells of a fourth type. The worker generates eight receiver profiles. The evaluator holds eight distinct real profiles from the same receiver donor and type. Every target group must support 24 cells for reciprocal tasks. No reference row appears in any A, B or C in this release.

Species comparisons match tissue and use one donor per side. Several runs from the same donor can contribute. For a modality task, A and B describe the same cells in two assays. All four populations come from one donor and batch. C and D use disjoint cells. The two marrow datasets use separate cells.

[Source selection and exclusions](../docs/matched-studies.md) · [257 matched lung pairs](releases/alpha-003-lung-controls.csv) · [Previous release](releases/alpha-002.json)

## Run a model

For benchmark runs use the [two-stage controller and private grader](../evaluation/README.md). It separates fitting on A/B from prediction using C, supplies a separate frozen in-context interface and omits the sequential episode ID from worker packets. The single-object export below is useful for inspection and custom trusted adapters.

[This mouse → mouse lemur example](examples/mouse-to-lemur.json) is one complete worker input. For the local release, a trusted runner can read a single example from the compressed stream using the Python standard library.

```python
import gzip, json

with gzip.open("../datasets/combined/model_inputs/inputs.jsonl.gz", "rt") as stream:
    item = json.loads(next(stream))
print(item["id"], item["output_shape"])
```

Give an isolated worker only one JSON object. Keep the filesystem, other episodes, donor codes, original cell IDs, fine cell labels and evaluator rows inaccessible to it. The prompt specifies an 8 × 64 JSON array of nonnegative integer counts. A and C use the giver columns. B and the requested output use the receiver columns. Feature IDs are local to the panel. Column positions across domains have no implied correspondence.

The compact view takes 32 features by anchor detection frequency and 32 more by the range of detection rates across the three anchor types. Break ties by detection, total counts and native order. Fit each side using only its visible anchors. This biases the view toward common features and anchor differences. Full native panels are available for models that accept sparse count matrices.

```bash
python -m alpha.export --id alpha-003-0020350 > one-task.json
python -m alpha.export --id alpha-003-0020350 --features 0 > full-panel.json
```

On the evaluator host, use the same feature count for the input and reference.

```python
from alpha.export import Reader
reader = Reader()
task = next(reader.tasks())
payload = reader.model_input(task, features=64)
reference = reader.reference(task, features=64)
assert list(reference.shape) == payload["output_shape"]
```

## Local data layout

For the existing release, authorized organizers can [install the verified alpha-003 ZIP](../CONTRIBUTING.md#alpha-003-organizer-access). It contains the three files needed for `Reader()` and `tools.paired_core`. The complete build layout below includes additional files.

The data folder is a sibling of the repository. `datasets/combined` is one persistent directory. Record the manifest version and task ID for reproducible runs. The builder stages changes temporarily, then replaces generated files in this directory. Avoid running evaluations during an update.

| Relative to `datasets/` | Contents |
|---|---|
| `sources/<family>/` | Public inputs or cached ranges, checksums and provenance.json |
| `staging/*.h5ad` | Thirteen sampled tables with 63,064 rows before task eligibility |
| `combined/metadata/` | Counts by source, cell type and donor, plus the benchmark coverage summary |
| `combined/cellanalogy_alpha.h5ad` | Organizer data with all eligible donor and type groups |
| `combined/episodes.jsonl` | Trusted task definitions with zero-based A/B/C/D row indices |
| `combined/model_inputs/inputs.jsonl.gz` | All worker payloads in task order |
| `combined/model_inputs/examples/` | One ready-to-read JSON per direction |
| `combined/manifest.json` | Sources, checksums, quotas and achieved coverage |

RNA counts in `X` use a separate block of columns per source. Restrict columns to `var.source == obs.source` for the selected source. Outside the block, zeros mean unmeasured. Use `var.feature_id`, `symbol` and the MTG authors' `ortholog` mapping when available. Protein and ATAC counts live in `obsm`, with feature names under `uns["protein_features"]` and `uns["atac_features"]`. Respect the corresponding `obs.has_protein` and `obs.has_atac` masks.

Only donor and type groups represented in selected tasks enter the combined file. Its 5,280 reserved rows include 4,432 used in D and extra rows in anchor-only groups. The 554 distinct source × receiver donor × target groups share donors. Use grouped analysis and keep dependent observations together. This development release has no independent donor holdout. It cannot establish generalization to new donors or clinical validity.

## Rebuild and extend

Run from the repository root. The source scripts use Python 3.12 with [these dependencies](requirements.txt). MTG metadata conversion also uses base R and curl. The original release used anndata 0.12.10, NumPy 1.26.4, SciPy 1.12.0, pandas 2.1.3 and h5py 3.11.0. Library versions can affect HDF5 byte hashes.

```bash
python -m pip install -r alpha/requirements.txt
python -m alpha.sources.tabula
python -m alpha.sources.mtg
python -m alpha.sources.bmmc
python -m alpha.sources.bmmc --source multiome
python -m alpha.sources.travaglini
python -m alpha.sources.adipose
python -m alpha.sources.prostate
python -m alpha.build --version alpha-003 travaglini_human adipose_human adipose_mouse prostate_human prostate_mouse tabula_human tabula_mouse tabula_lemur mtg_human mtg_marmoset mtg_rhesus bmmc_cite bmmc_multiome
python -m alpha.check
python -m alpha.coverage
python -m alpha.reliability  # Development data only
python -m alpha.inventory
python -m alpha.controls
python -m unittest discover -s tests -q
```

To extend an existing alpha-002 installation, stage the three additional studies with the Travaglini, adipose and prostate commands above. Run `python -m alpha.build --extend --version alpha-003 travaglini_human adipose_human adipose_mouse prostate_human prostate_mouse` and regenerate the inventory and controls.

For an existing alpha-003 release, skip retrieval and building. Run `python -m alpha.check` to verify all retained count matrices against staging, every episode's donor eligibility and partition, and the alignment of the entire worker stream.

To add another domain, create a validated staged H5AD following [the source contract](build.py). Use one species, tissue and assay per file. Give each study family a distinct prefix before the first underscore. The default comparison requires compatible labels, the same family and the same tissue. The explicitly reviewed exception connects Travaglini human lung to the two 10x v2 Tabula animal lungs. The paired loader currently accepts one protein panel and one ATAC panel. Additional panels require feature alignment first.

With a newly staged and reviewed source named `mtg_newspecies.h5ad`, the command would be `python -m alpha.build --extend --version alpha-004 mtg_newspecies`. It verifies previous input checksums and retains existing sources. Use a new version in the manifest for each update. A replacement input requires an explicit rebuild with the full list. After updates, rerun the check and inventory. The builder checks the new index and exports all model inputs before publishing in place. It creates no numbered aliases or additional release folders. Never join row numbers between versions.

## Sampling and interpretation

The sampler keeps at most 96 observations per donor and type, additionally stratified by batch for paired assays. It cycles through targets, retains at most 512 unordered anchor triples and target combinations per pair, and rotates donors. The same cells recur across contexts. Reversing a direction reuses the same reserved partition. A worker must be reset between episodes.

* **Lung** uses exact Cell Ontology matches and 10x 3′ data. We excluded pooled donors and flagged contamination or mixed cells in the lemur release. No single four-type template survived the three-species check. Pairwise tasks remain feasible. Travaglini matches animal chemistry at 10x v2. Tabula Sapiens uses v3. Preparation and sampling differ across studies.
* **Adipose** uses subcutaneous human and inguinal mouse 10x nuclei from [Emont et al.](https://doi.org/10.1038/s41586-022-04518-2). We excluded Drop-seq and high-fat-diet mice.
* **Prostate** uses normal tissue from [Joseph et al.](https://doi.org/10.1002/path.5751), with a 48-cell cap per donor and type. Repeated regions count once. Digestion and enrichment differ between the two species.
* **Cortex** uses author consensus labels and annotation-guided sampling windows. Chimpanzee and gorilla metadata help define the candidate panel. This alpha includes expression from the other three primates only. Shared annotations can encode information from the original joint analysis.
* **Bone marrow** uses one seeded window per site 1 donor and assay, 768 cells for CITE-seq and 512 for Multiome before capping. Windowed sampling can preserve original ordering effects. Avoid inferring natural population proportions. Keep each of the three shared donors in the same split across both assays.

## Sources and attribution

* Lung data come from [Travaglini et al.](https://doi.org/10.1038/s41586-020-2922-4), [Tabula Sapiens](https://doi.org/10.1126/science.abl4896), [Tabula Muris Senis](https://doi.org/10.1038/s41586-020-2496-1) and [Tabula Microcebus](https://doi.org/10.1038/s41586-025-09113-9). The [source script](sources/tabula.py) pins each asset and hash.
* The [example](examples/mouse-to-lemur.json) contains selected count rows and columns from the [Tabula Muris Senis collection](https://cellxgene.cziscience.com/collections/0b9d8a04-bb9d-44da-aa27-705bb65b54eb) and [Tabula Microcebus collection](https://cellxgene.cziscience.com/collections/a137437b-d284-4a27-b1e9-36958a8f92c1), curated and distributed by CZ CELLxGENE Discover. We sampled and reordered observations, selected features, omitted identifiers and converted to JSON. See the [CELLxGENE contribution terms](https://cellxgene.cziscience.com/docs/032__Contribute%20and%20Publish%20Data) and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* Cortex counts and labels come from [Jorstad et al.](https://doi.org/10.1126/science.ade9516), the [MTG collection](https://cellxgene.cziscience.com/collections/4dca242c-d302-4dba-a68f-4c61e7bad553) and [author files](https://github.com/AllenInstitute/Great_Ape_MTG).
* Paired count layers come from [Open Problems BMMC](https://proceedings.mlr.press/v176/lance22a.html). The [source script](sources/bmmc.py) pins each public object and records checksums for ranges read.
