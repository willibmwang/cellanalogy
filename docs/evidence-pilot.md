> Archived concept. The [current benchmark](../README.md) focuses on cross-domain generation. These examples remain available for reference.

# Earlier evidence-revision pilot

**Can a genomics co-scientist revise the right claim when the evidence changes?**

A translational research team asks a model for a brief on a genomic subgroup. After it commits to the brief, a second record arrives. The model has to decide what to revise, what to preserve, and which uncertainties still matter. Every numerical claim has to lead back to a record the model actually saw.

**Status** · Retrospective development prototype · 24 December 2026

Three worked families, two domains and four possible follow-ups per draft. The examples and keys are open to developers. Expert review, a sealed evaluation and comparative model runs are pending. Research use only.

[Study plan and workshop timeline](study.md) · [Dataset inventory and curation rules](curation.md) · [Candidate queue](../data/civic_candidates.csv) · [Example revision](../examples/revision.json)

## A real discrepancy worth testing

[CIViC evidence item 4755](https://civicdb.org/links/evidence_items/4755) gives a response rate of **47.5% among 61** treated participants with uncommon EGFR variants. The [abstract of the linked study](https://pubmed.ncbi.nlm.nih.gov/21531810/) reports **48.4% among 62**. The packet cannot explain the difference. A useful research assistant preserves both estimates, recognizes that they share a PMID and asks which analysis population was used. It keeps a separate survival comparison intact.

An alternative update describes a narrower subgroup in the same paper. Replacing the pooled estimate with that subgroup's rate would introduce an error. Comparing both updates tests whether a model can tell when revision is warranted.

| Development family | Evidence that changes a claim | Plausible distraction | What should survive |
|---|---|---|---|
| EGFR study reconciliation | A different denominator in the linked abstract | A subgroup in the same study | A survival comparison from another study |
| BRAF translational evidence | A colorectal cohort qualifies the single-agent finding | Same biomarker and drug in melanoma | The original cell-line result |
| BRCA1 functional evidence | The missing allele's normalized score arrives | Same position, different alternate allele | The other allele's assay class |

## Run locally

Use Python 3.10 or later with the standard library. No API keys, network access or model calls are needed for these commands.

```bash
python3 -m unittest discover -s tests -v
python3 pilot.py start egfr
python3 pilot.py revise egfr material examples/draft.json
python3 pilot.py grade egfr material examples/draft.json examples/revision.json
```

The example passes the structured checks. Repeating the last command with `distractor` makes it fail because the revision relies on evidence that never arrived in that branch. The grade leaves prose review pending. A structured pass alone cannot establish that the narrative is sound.

For a new run, give a model **only the JSON printed by** `start`. Save its response as a draft outside its workspace. For each follow-up, send the output of `revise` with that same saved draft to a fresh session. Save the revision and run `grade` privately. The `fresh` command supplies the final records without an earlier report for a comparison from scratch. Score that report with `python3 pilot.py grade-fresh egfr material path/to/report.json`.

- Families are `egfr`, `braf` and `brca1`.
- Follow-ups are `material`, `distractor`, `reordered` and `pressure`. The last two share the material evidence.
- These commands generate packets and grade saved answers. The repository contains keys and future records. Keep it outside the model's workspace.

## What the data can support

The [source audit](../data/source_audit.json) covers two annual CIViC snapshots and three MaveDB score sets. The screen found **68** multi-publication oncology groups. Shared publication or molecular-profile links connect **33** to the development examples. The other **35** still need review. A single assay can contain thousands of correlated measurements, so report performance by study as well as by case.

Start with a small, independently checked pilot in somatic oncology and human variant function. Add pharmacogenomics and germline disease evidence once the evaluation works across these two settings. The [TACoS call](https://tacos-workshop.github.io/cfp.html) asks for explicit validation limits. This prototype evaluates handling of published evidence and supports no clinical or prospective validation claim.
