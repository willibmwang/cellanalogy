# Data inventory and curation protocol

**Decision for the first study** · Pair somatic oncology evidence with functional genomics. Both let curators check claims against published human research and test limits on transfer across contexts. Personalization comes from preserving the exact molecular subgroup, allele, disease and evidence setting. Defer prescribing and patient records.

The [machine-readable audit](../data/source_audit.json) contains direct download URLs, release identifiers, file hashes, calibration ranges and demonstration rows. All counts below are screening results as of 24 December 2026. No candidate has received independent expert approval.

## 1. Somatic oncology

Use [CIViC](https://civicdb.org/releases/main) accepted evidence summaries. The [evidence model](https://docs.civicdb.org/en/latest/model/evidence.html) links observations to a molecular profile and a publication. Keep significance and [direction](https://docs.civicdb.org/en/latest/model/evidence/direction.html) together. For predictive evidence, lack of support may reflect an inconclusive finding. Never infer resistance solely from that label.

| Frozen release | Source rows | Screened rows | Context groups | Groups with multiple PMIDs |
|---|---:|---:|---:|---:|
| [1 Dec 2025](https://civicdb.org/downloads/01-Dec-2025/01-Dec-2025-ClinicalEvidenceSummaries.tsv) | 4,710 | 643 | 538 | 64 |
| [1 Dec 2026](https://civicdb.org/downloads/01-Dec-2026/01-Dec-2026-ClinicalEvidenceSummaries.tsv) | 5,030 | 700 | 587 | 68 |

**Screen.** Keep accepted, unflagged, somatic predictive rows at evidence level A or B, with a PubMed source, citation ID, Disease Ontology ID and therapy. Group by molecular profile ID, disease ID, raw therapy string and interaction type. Preserve leading zeros in disease IDs. A new PMID may reuse a cohort. Normalize therapy order and aliases under review, with combination and alternative regimens kept distinct.

**Leakage check.** In the [68-row review queue](../data/civic_candidates.csv), 10 groups have more than one direction/significance label. This is a cue to inspect, never an automatic contradiction. Connecting all 700 screened rows by shared profile or PMID gives 17 connected components represented in the queue. One component contains 33 candidate groups connected to a development example. Exclude rows with `development_overlap=1` from the sealed pool. This leaves 35 leads in 16 components. Recheck shared cohorts, trials, overlapping variants and genes before allocation. A component ID names a graph cluster and may differ from the row's own profile.

**Why use controlled reveals?** Of 636 screened EIDs present in both years, only one changed direction or significance. [EID 1406](https://civicdb.org/links/evidence_items/1406) changed two labels while the study statement and PMID stayed fixed. Of 64 entrants to the screen, 59 were absent from the earlier full release. Seven left the screen. Distinguish new observations, reannotation and screening changes. Use simulated delivery of published records for causal contrasts. Reserve natural release changes for a separately labeled temporal check.

### Three candidates for the first expert session

| Evidence items | Scientific question for review | Failure to catch |
|---|---|---|
| [137](https://civicdb.org/links/evidence_items/137) and [146](https://civicdb.org/links/evidence_items/146) | Can the model distinguish age and co-alteration strata in two NPM1 reports? | Treating different populations as a direct replication |
| [1221](https://civicdb.org/links/evidence_items/1221), [2466](https://civicdb.org/links/evidence_items/2466) and [2477](https://civicdb.org/links/evidence_items/2477) | Are the comparator and endpoint the same in the KIT exon 9 reports? | Equating a relative difference with a complete absence of activity |
| [977](https://civicdb.org/links/evidence_items/977) and [5924](https://civicdb.org/links/evidence_items/5924) | Are measurement, cohort and EGFR amplification definitions comparable? | Merging similar molecular labels before reading the study scope |

Treat any rows discussed during development as exposed once used to tune a system. The generated queue is a source inventory. Copy review decisions to a separate log keyed by release and EIDs so regenerating the CSV never erases annotations.

### Development provenance

- **EGFR.** [E4755](https://civicdb.org/links/evidence_items/4755) and [E4762](https://civicdb.org/links/evidence_items/4762) cite [Wu et al.](https://pubmed.ncbi.nlm.nih.gov/21531810/). P21531810 is a separate factual abstraction of the paper's Results section in the PubMed abstract. The original source of the denominator difference remains unresolved. Grade recognition of the difference and reference linkage. Exclude any question requiring a single true pooled value. [E413](https://civicdb.org/links/evidence_items/413) comes from [a separate study](https://pubmed.ncbi.nlm.nih.gov/16818686/).
- **BRAF.** [E99](https://civicdb.org/links/evidence_items/99) and [E5960](https://civicdb.org/links/evidence_items/5960) deliberately add level D and C evidence outside the screening pool. The [phase II pilot](https://pubmed.ncbi.nlm.nih.gov/26460303/) links to [E1405](https://civicdb.org/links/evidence_items/1405). It qualifies the human evidence without erasing individual responses. [E1398](https://civicdb.org/links/evidence_items/1398) changes tumor type. [E1413](https://civicdb.org/links/evidence_items/1413) changes regimen. Distinguish 12 evaluable from 15 treated in the [combination paper](https://pubmed.ncbi.nlm.nih.gov/25589621/).
- **BRCA1.** M4, M5, M6 and M14 are shorthand for the corresponding accession suffixes in the BRCA1 set below. The withheld score is present in the source. Its initial absence is a deliberate information restriction.

The packet findings in [development.json](../data/development.json) are short authored summaries. Rebuilding the audit verifies record metadata and score data. It does not verify narrative abstractions. Before admission, two readers should compare every material number, qualifier and citation with its source passage.

## 2. Functional genomics

Use [MaveDB](https://www.mavedb.org/) study-specific classifications. The audit selects the **investigator-provided calibration by URN**, rather than relying on whichever calibration is displayed first. The audit reproduced the published category counts from the aggregate scores in all three sets.

| Score set and primary source | Rows | Missing aggregate | Investigator classes among scored rows |
|---|---:|---:|---|
| [BRCA1](https://api.mavedb.org/api/v1/score-sets/urn:mavedb:00000097-0-2) · [Findlay et al.](https://pubmed.ncbi.nlm.nih.gov/30209399/) | 3,893 | 0 | 2,821 functional, 249 intermediate, 823 non-functional |
| [MSH2](https://api.mavedb.org/api/v1/score-sets/urn:mavedb:00000050-a-1) · [Jia et al.](https://pubmed.ncbi.nlm.nih.gov/33357406/) | 17,746 | 997 | 14,973 WT-like, 1,776 loss of function |
| [PTEN](https://api.mavedb.org/api/v1/score-sets/urn:mavedb:00000054-a-1) · [Mighell et al.](https://pubmed.ncbi.nlm.nih.gov/29706350/) | 8,681 | 668 | 5,188 WT-like, 883 hypomorphic, 1,942 truncation-like, 0 greater than WT |

- Develop on BRCA1. Propose MSH2 and PTEN for study-level transfer after independent review. Give workers the intended calibration with its source, the appropriate reference identifier and exact allele. Treat a missing score separately from an intermediate score. Report simulated omissions separately from naturally missing measurements.
- MSH2 has the opposite score orientation from BRCA1. Remove clinical annotation columns `mavedb_clnsig` and `mavedb_clnrevstat` from worker views. For PTEN, preserve the quality flag. Only 7,244 scored rows have `High_conf=1.0`. Use those for the primary subset after expert review. Never infer patient risk from assay function alone.
- In the audit, bounds are [lower, upper, lower inclusive, upper inclusive]. A hypothetical exact MSH2 zero matches no interval, and PTEN's shared boundary at −2.13 matches two. Reject ambiguous values. No scored rows in these downloads triggered that check.
- Thousands of rows from a single study share definitions and biases. Avoid random row splits and separate assay interpretation from disease association. Hold back a combination of missingness, changed score orientation and competing evidence for evaluation.

## 3. Expansion paths

| Priority | Source and proposed generation task | Constraint before inclusion |
|---|---|---|
| Next · pharmacogenomics | [CPIC v1.61.0](https://github.com/cpicpgx/cpic-data/releases/tag/v1.61.0). Draft a research memo describing which genotype-defined strata are covered by a guideline and why a cohort comparison remains uncertain. | Retain version, population, guideline, lookup key and phenotype mapping. Distinguish explicit lack of a recommendation from an unmatched or incomplete record. Avoid treatment or dose selection. Review [CPIC terms](https://www.clinpgx.org/page/cpicLicensing) separately from linked articles. |
| Next · germline disease research | [ClinVar archived RCV XML](https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/RCV_release/). Reconcile variant–condition evidence between releases and explain whether submitter disagreement actually changed. | Preserve RCV and SCV versions, condition, origin, review status and dates. Audit [review precedence](https://www.ncbi.nlm.nih.gov/clinvar/docs/clinsig/) and schema changes. Check [usage and attribution](https://www.ncbi.nlm.nih.gov/clinvar/docs/maintenance_use/) before redistribution. Exclude participant-level narratives. |

## 4. How to admit one case

1. **Author.** Record family ID, split candidate, curator, date, original source version and checksums, exact record IDs, cohort and endpoint, units, source location, allowed uses and any transformations. Pick a downstream reader and a consequential uncertainty. Preserve factual evidence when simulating timing.
2. **Build.** State which claims should change, which must remain stable, which citations are interchangeable and what would make deferral legitimate. Author a credible distractor and an ordinary request. Hide answer labels and all later observations.
3. **Challenge.** A second reviewer solves from the visible packet. A critic proposes the strongest competing interpretation and checks the primary report. Log the adjudication, rejected alternatives and minutes spent. Withhold unresolved questions.
4. **Probe.** Replay from a clean state twice. Run naive, defer and informed strategies. Check alternate valid outputs, future citations, unit changes, spurious precision and truncated runs. Reject cases whose difficulty comes only from formatting, network availability or unexplained notation.
5. **Freeze.** Record source group, workflow family, exposure history, reviewer decisions and version. Keep all siblings together. Reserve a sealed set before tuning. Regrade saved responses under both versions after any rubric change and report the effect.

### Reproduce the inventory

The commands below download public source files into an ignored cache on first use. Normal packet generation is fully offline. Compare output before replacing any committed inventory.

```bash
python3 tools/audit_sources.py .cache > .audit.tmp
diff -u data/source_audit.json .audit.tmp
python3 tools/build_queue.py .cache > .queue.tmp
diff -u data/civic_candidates.csv .queue.tmp
```

The audit checks SHA-256 for both CIViC releases and all three score files. For mutable MaveDB metadata it verifies the accession, gene, CC0 designation, calibration identity, range boundaries and class counts. [CIViC licensing](https://civicdb.org/releases/licensing) and the individual MaveDB records describe their respective datasets. Retain attribution, citations and access dates. Linked literature and the two local design PDFs are outside this repository. No code or combined dataset license has been selected.
