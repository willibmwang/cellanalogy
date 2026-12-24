# Spleen confirmation set

This retrospective test asks whether a model can transfer from mouse to human in a tissue and study donors held out of [alpha-003](../alpha/releases/alpha-003.json). The reverse direction is secondary. Both source studies contributed lung data to development. The split supports a claim about **new tissue and new donors within those studies**. It cannot establish transfer to a new study, patient-level clinical utility, or absence of pretraining exposure to these public atlases.

## Eligibility audit

The [staging script](../alpha/sources/spleen.py) checks the development H5AD against the committed release hash. It excludes every study-local donor represented anywhere in that matrix, including reserved cells and both directions. All four included Tabula human donors and all 14 included Tabula mice have individual codes. No included mouse pool contains a confirmation animal.

| Exclusion applied to spleen | Humans left | Mice left | Templates per direction |
|---|---:|---:|---:|
| All included development donors | 3 | 3 | 12 |
| Also exclude donors in the original lung files, expanding 10x mouse pools | 3 | 2 | 0 |
| Also exclude the mouse Smart-seq2 lung file | 3 | 0 | 0 |

The first row defines the split. Ten of the 13 spleen mice and three of the six human donors with the selected chemistry also occur in the included lung matrices. One remaining mouse belongs to an excluded lung pool. All three remaining mice have Smart-seq2 lung data outside the benchmark. The audit expands pooled mouse IDs and normalizes the different order of the age, sex and animal fields in the plate records. **Keep these external lung records out of development.** Any future expansion of the development donor list requires a fresh audit. This check uses study identifiers and cannot detect unrecorded donor overlap across unrelated studies.

| Exact cell ontology label | Smallest human group | Smallest mouse group | Eligible role |
|---|---:|---:|---|
| Macrophage (CL:0000235) | 388 | 54 | Anchor or target |
| B cell (CL:0000236) | 1,798 | 972 | Anchor or target |
| Natural killer cell (CL:0000623) | 356 | 23 | Anchor |
| Plasma cell (CL:0000786) | 369 | 10 | Ten-cell anchor |
| Mature NK T cell (CL:0000814) | 63 | 82 | Anchor or target |

Group sizes are pre-sampling minima across the three retained donors of each species. The script samples at most 96 cells per donor and type without replacement, using seed 20261224. Each template requires three different donors on **each** side who can individually supply 11, 11 and 10 cells of the three anchor types and at least 24 of the fourth type. Sixteen cells provide C and eight distinct cells remain reserved for D in the reciprocal direction. Each of the nine receiver donor–target groups per direction has at least eight additional real cells absent from every A/B/C/D assignment.

The 36 mouse-to-human episodes represent 12 templates, three target types and **three human donors**. Donors and target cells recur across templates. Report individual donors alongside aggregate results. Keep every direction out of tuning, example selection, feedback development and pilot calls. The staging check uses metadata, count validity and row assignments only. It provides no evidence about model performance or noninferiority.

## Sources and counts

* [Tabula Sapiens](https://doi.org/10.1126/science.abl4896) · [collection](https://cellxgene.cziscience.com/collections/e5f58829-1a66-40b5-a624-9046778e74f5) · [pinned spleen H5AD](https://datasets.cellxgene.cziscience.com/5498457f-6a18-4766-b9a3-a2c8c4662703.h5ad). The file has 70,448 rows. Of these 55,454 use 10x 3′ v3. After donor exclusion 32,124 remain. The staged panel has 1,407 cells and 60,606 genes. Human 10x rows carry the source annotation `ambient_removal=decontx`.
* [Tabula Muris Senis](https://doi.org/10.1038/s41586-020-2496-1) · [collection](https://cellxgene.cziscience.com/collections/0b9d8a04-bb9d-44da-aa27-705bb65b54eb) · [pinned spleen H5AD](https://datasets.cellxgene.cziscience.com/45c07569-0bba-4fc3-ad5d-adf3ebae4fe4.h5ad). All 35,718 rows use 10x 3′ v2. After donor exclusion 6,628 remain. The staged panel has 1,022 cells and 17,943 genes.

Both files are tissue views of larger atlas releases, marked as secondary data. Use each view once and avoid concatenating all-organ copies. Retain whole cells from normal spleen (UBERON:0002106) with an individual code, a specific CL label and the specified chemistry. Take nonempty, nonnegative integral gene counts from `raw.X` and retain native feature IDs. The human batch is the source 10x run and the mouse batch uses the donor as proxy. Chemistry, age, preparation and annotation differences can affect apparent cross-species transfer. A shared CL label alone does not verify biological equivalence. Observe [CELLxGENE terms](https://cellxgene.cziscience.com/tos).

## Organizer procedure

Run from the repository root with the alpha requirements installed and the original alpha-003 combined release present.

```bash
python -m alpha.sources.spleen
python -m alpha.sources.spleen --offline
python -m unittest discover -s tests -p 'test_spleen*.py'
```

The first command downloads missing pinned sources and writes a local provenance record under `../datasets/sources/tabula_spleen/`. It constructs both matrices in a temporary staging directory and verifies the prospective assignments in memory with the production template builder and verifier. Passing the audit installs the following files together in `../datasets/staging/confirmation_spleen/` with no change to the development release.

* `tabula_spleen_human.h5ad`
* `tabula_spleen_mouse.h5ad`
* `manifest.json` with source hashes, measured coverage, matrix hashes and a digest of the role assignments

Use `--offline` to forbid downloads. Repeating either command on an existing lock verifies the hashes, donor isolation, assignment digest and coverage without overwriting it. Keep the directory on the organizer side. The procedure creates no worker packets and computes no hidden scores.

## Confirmation partition

After staging, `python -m alpha.confirmation` builds in temporary storage and independently checks all counts against the individual matrices. It installs an organizer-only [partition manifest](../alpha/releases/alpha-003-confirmation.json), task index and matrix in `../datasets/combined/confirmation/`. Intermediate model inputs are discarded. The development manifest and its default worker stream are unchanged. Repeating the command checks the existing lock and assignments. The holdout is logically separate on organizer storage. The lock detects changes and does not provide cryptographic secrecy.

The evaluation CLI defaults to development. After freezing the methods and completing the pilot review, use `--confirmation --suite human` on the direct runner for the 36 primary episodes, or `--confirmation --suite full` to include their 36 reciprocals. Supply `--confirmation` on the subsequent score command. Compare all systems only after every eligible submission has been collected. With three receivers per direction the 10% contrast is descriptive. Do not tune based on its observed value.
