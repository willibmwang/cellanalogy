# Minjun’s playbook for biological validation

**Current priority · [M3 feature alignment](#m3).** Finish the M2 handoff and run the M3 mapping audit before expanding model runs. Withhold donor-specific generalization claims pending independent checks of receiver panel selection. The [paired review](paired-robustness.md) requires Stratified B and compares the original ranking with the mean of 100 reference losses.

**Start with one question.** If the human receiver, anchors and two missing populations stay fixed, does changing the animal source improve either prediction? A model could tell two cell types apart by copying C and still miss everything specific to the receiver. M1 measures that shortcut. M2 tests the receiver, M3 tests the gene panels and M4 tests whether the conclusions generalize.

[First joint check and private interface](../CONTRIBUTING.md#first-joint-check) · [M1 · Cortex and shortcuts](#m1) · [M2 · Receiver specificity](#m2) · [M3 · Gene panels](#m3) · [M4 · Generalization](#m4)

Work from the repository root. All work here is offline. **Existing** commands run against the checkout or the prepared organizer host. **Proposed** commands describe interfaces to implement in your PRs. Use fresh directories for each run. Keep the alpha release, grader, original pilots and [spleen confirmation](spleen.md) unchanged.

| Where | Work to do | Evidence for review |
|---|---|---|
| Checkout only | Review definitions and public counts. Write deterministic synthetic tests. Keep scientific imports inside the measured-data path where possible. | Code, invented examples, test log with pass and skip counts, rationale and an aggregate exclusions table. |
| Organizer host | Use the installed alpha environment and authorized local development data. Verify release and index checksums before computing matches. Grade controls locally. | Reviewed aggregate counts and results. Keep assignments, row indices, donor codes, request hashes, predictions, manifests, traces and linkage files private under ignored `runs/`. |
| Without measured data | Finish and review the synthetic path. Mark each measured check pending and give the organizer the exact command. | Distinguish expected counts from reproduced counts. A fixture pass cannot verify actual eligibility. |

Never paste measured rows into a coding agent, PR or issue. A worker may receive only the approved isolated observation. Anshul owns the worker and replay code. You own eligibility, controls, private grading of locked results, statistical interpretation and the biological draft. Give Will a recommendation when a finding changes the scope, success criterion or spending decision.

## M1

**[M1 merged](https://github.com/willibmwang/cellanalogy/pull/1) · Verify the cortex matches and copying controls on current `main`.** M2 through M4 are follow-up PRs. Bring one synthetic walk-through, the reviewed denominator and any unresolved exclusions to the December 30 meeting.

### Build the matched cortex comparison

For measured checks, [download and verify the alpha-003 ZIP](../CONTRIBUTING.md#alpha-003-organizer-access) and [build the two private indexes](../CONTRIBUTING.md#reproduce-the-index). The data directory is `../datasets/combined/` relative to your checkout. The pinned ZIP is sufficient for the matcher.

**Existing checks** work in a clean checkout with Python’s standard library.

```bash
git status --short --branch
python3 -m unittest discover -s tests -p 'test_paired_core.py' -v
python3 - <<'PY'
import csv
with open("alpha/metadata/paired_core.csv") as f:
    for r in csv.DictReader(f):
        if (r["level"], r["family"], r["tissue"]) == ("direction", "animal-human", "middle temporal gyrus"):
            print(r["direction"], r["contrasts"], r["pairs"], r["receiver_donors"])
PY
```

Expect 8 contrasts and 24 marmoset pairs, 11 contrasts and 33 rhesus pairs, each with three human receivers. These are **marginal counts**. Only a private join can identify which receivers and targets match. Review the [six candidate contrasts](reconstructed-tasks.md#cortex-giver-comparison) and [MTG source checks](../alpha/sources/mtg.py). The study supplies a shared cluster taxonomy and matched assay chemistry. Shared labels support a comparison, but a consensus taxonomy built across species can make the apparent alignment easier. Sample selection and animal donors also change with species.

The [organizer command](../tools/mts_minjun_index.py) runs the [matcher](../tools/mts_minjun_cortex.py). See the [synthetic tests](../tests/test_mts_minjun_cortex.py) and [review of the six contrasts](mts-minjun-cortex-review.md) for inclusion decisions, exclusions and aggregate counts. Start with [the core writer](../tools/paired_core.py) and [the matching tests](../tests/test_reconstruct_pairs.py).

1. **Validate the inputs.** On the organizer host, rebuild the index twice with the [existing commands](../CONTRIBUTING.md#reproduce-the-index) using two fresh directories. Compare both coverage files with the checked-in CSV and both sets of file checksums with each other. Check each manifest against the verified alpha-003 snapshot. Reject duplicate or unresolved request keys. Join `pairs.jsonl` fields `first` and `second` to `components.jsonl` by `request_sha256` and read the nested `task`.
2. **Verify each pair.** Keep RNA → RNA from `mtg_marmoset` or `mtg_rhesus` to `mtg_human`. Within a pair require identical ordered A and B rows, the same 11/11/10 anchor blocks and two distinct targets outside the anchors. Verify donor consistency of A/C and B/D, 16 C cells per query, eight hidden D cells per target and no visible row overlapping any hidden row. Use [pools](../evaluation/calibration.py) across the **entire** development release for the eight spare cells required per receiver target.
3. **Match across species.** Use the receiver source and donor, ordered anchor codes, exact ordered B rows, ordered target codes, each target’s D row set and ordered receiver feature IDs as the join key. With an initialized reader, unpack `spec, _, _ = reader.panel(task, 1, 64)` and compare all 64 entries of `spec["feature_ids"]` in order. Preserve the original first/second orientation. Reject ambiguous many-to-many matches. Human B and D must coincide across species. Animal A and C change. Matching uses annotations and row membership, with feature selection from visible anchors only.
4. **Review biology before grading.** For every candidate, record whether all five labels refer to comparable populations under the source annotations. For example, compare the two IT groups separately from IT versus oligodendrocyte. Predict which contrast should be easier and what result would contradict that prediction. Check label granularity, mixed annotations, technical strata, pooled donors and repeated individuals. Use [donor_key](../alpha/coverage.py) and documented identity links. Recount the intersection supporting **both targets and all anchors together**. Retain each template only with at least three distinct marmosets, three rhesus macaques and three shared humans after exclusions.
5. **Write the private mapping.** Follow the [shared contract](../CONTRIBUTING.md#first-joint-check) exactly. Emit two rows per comparison in `comparison.jsonl` with `comparison_id,giver,split,first,second`. Use one stable comparison ID and split across the two givers. Preserve the request hashes in target order. Check deterministic output on shuffled input. The pre-review expectation is **6 contrasts × 3 human receivers = 18 matches, 36 pairs and 72 distinct requests**. Explain every difference. Never relax eligibility to hit the expected number.

In the PR, tabulate stage, reason, unit, entering count, excluded count and retained count. Separate unmatched pairs from dropped matched comparisons and templates lost after the donor check. Count one primary exclusion per unit and list overlapping concerns in notes. Keep individual evidence private. A corrupted manifest, duplicate link or exposure of D is a failed build, never a biological exclusion.

**Toy fixture.** Invent one ordered anchor triple and targets X and Y. For each of three synthetic human receivers, create one pair from each animal species, with three distinct donors per species. Give the two animals the same human B, Dₓ, Dᵧ and receiver panel for that receiver. Expect three matched comparisons, six mapping rows and twelve distinct requests. Reverse the file order and expect identical output. Change one species’ B rows for one receiver or reorder its panel. The defective match must fail. Two surviving receivers cannot support the template. Also test swapped target order, a duplicated key, a donor alias and a target with only seven spare cells. Keep the join fixture small and test full shapes separately.

### Reproduce the shortcut on the separate 59-pair preview

Use [paired.build](../evaluation/paired.py) and [paired_score.controls](../evaluation/paired_score.py). The aligned human control puts A/C on B’s own gene panel and column order. The native cross-species and cross-assay tasks do not promise that alignment. Copying C is meaningful here only on the 23 aligned human pairs.

**Existing organizer check** prints arm summaries only. Run it where local measured data are already installed.

```bash
.venv/bin/python - <<'PY'
from alpha.export import Reader
from evaluation.paired import build
from evaluation.paired_score import controls
r = Reader()
audit = controls(r, build(r))
for arm, methods in audit["summary"]["arms"].items():
    for name, stats in methods.items():
        print(arm, name, round(stats["pass_pct"], 2), round(stats["reversed_pass_pct"], 2))
PY
```

The [Copy-C controls](../tools/mts_minjun_controls.py) and [tests](../tests/test_mts_minjun_controls.py) cover both aggregations and deterministic copying. Use the same four prediction-to-reference distances, single B-derived bandwidth and fixed seeded B threshold as [the grader](../tools/audit_paired_plan.py). For each draw, require a lower mean loss under the correct assignment and a win over the fixed B prediction on **both** targets, all by more than 10⁻¹². Average the resulting binary decisions. Testing the average distances instead changes the question.

| Check on the original preview | Replication target | What to verify |
|---|---:|---|
| Copy the first eight rows of each query in the human arm | 19/23 pairs | Generate X from Cₓ and Y from Cᵧ independently. Regrade the exchanged forecasts. |
| Sample eight distinct rows from each C, 100 repetitions | 81.35% task-proportional, 84.63% balanced | Reuse the original sampling streams. Separately send the same copied matrix to both targets and expect zero joint passes from assignment ties. |
| Sample C in the human arm and independent B elsewhere | 42.44% task-proportional across 59 pairs | Use one control value per pair from the repeated draws. The historical 34.45% uses balanced arms and 50/25/25 weights. |
| Independent B draws, unused real targets, exchanged real targets | [Published arm values](paired-batch.md#offline-checks-on-the-selected-pairs) | Match the donor/direction-balanced results and report the task-proportional values alongside them. Fixed identical B must pass zero pairs. |

For task-proportional results, average `passed` in the individual control rows with equal weight per assigned pair. The [scorecard](../evaluation/paired_report.py) expects binary model attempts and casts passes to integers. Keep fractional control means out of it. For the mixed control select exactly one method per pair. For the preview’s balanced rate, average within receiver and direction, across receivers in each direction, then across directions in each arm. Combine balanced arms in proportion to their 24/23/12 pair counts for the current report. Keep the old weighted result labeled separately. The 100 repetitions measure sensitivity to sampling the same cells. They add no donors.

**Reproduce M1.** Run `bash tools/mts_minjun_verify.sh` on the organizer host to build both indexes, compare them and run the matcher and controls in a new private directory. It runs the [handoff check](../CONTRIBUTING.md#first-joint-check) and exits nonzero for any `REVIEW` result. A documented alias change can legitimately alter the count. Inspect the reports before using a changed roster. The [exclusion ledger](mts-minjun-cortex-review.md#organizer-run-and-exclusion-ledger) explains the expected counts.

To run the steps separately with an existing verified index in `runs/paired-core-review`, use the commands below. The first test needs only the standard library.

```bash
python3 -m unittest discover -s tests -p 'test_mts_minjun_cortex.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_mts_minjun*.py' -v
.venv/bin/python -m tools.mts_minjun_index --release ../datasets/combined --index runs/paired-core-review --output runs/m1-cortex --check-handoff
.venv/bin/python -m tools.mts_minjun_controls --output runs/m1-controls
```

**Handoff.** Anshul gets the private index checksum through the organizer workflow, expected counts and a command to serve isolated inputs using the shared interface. Compare your hand calculation for a perfect pair, swap, tie and one-sided win with his tests. Reconcile any divergence in the roster, sampling or aggregation before interpreting model differences. The December PR can document a pending organizer check. Mark measured replication complete only after it ran.

**Agent prompt for M1**

```text
Review the merged M1 code and docs/mts-minjun-cortex-review.md on current main.
Use only synthetic fixtures and checked-in metadata. Run the Minjun starter,
the full check if dependencies are available and tests/test_mts_handoff.py.
Show why changing one B row loses a match and triggers the three-donor floor.
Check both Copy-C aggregations and explain why identical predictions must fail.
Return the commands, counts, failures and questions for Anshul. Separate
synthetic evidence from organizer checks. Do not access private records,
make provider calls, edit code, commit or push.
```

## M2

**Measure what the receiver contributes and how often a B-only rule passes.** Treat donor specificity and the strength of the fixed pass threshold as two separate experiments.

### Hold the query fixed and rotate the receiver

[Existing donor controls](../alpha/donor_controls.py) fix A, C and the first receiver’s B-selected panel for single queries. The [original count](../alpha/metadata/README.md#what-two-real-data-checks-found) is 6,808 matched inputs across 2,070 templates. Verify that baseline on the organizer host.

```bash
.venv/bin/python - <<'PY'
from alpha.donor_controls import index
from alpha.export import Reader
rows = list(index(Reader()))
print(len(rows), len({r["comparison"] for r in rows}))
PY
```

**Proposed** `tools/mts_minjun_receiver.py` and `tests/test_mts_minjun_receiver.py` extend the design to whole pairs. Start with animal → human templates. Keep the aligned human preview separate because its giver donor must also differ from every receiver used in the swap.

1. Select a complete template with three jointly eligible donors on each side. Fix one animal A, Cₓ and Cᵧ at a time. Rotate over each eligible receiver’s B, Dₓ and Dᵧ. Repeat with the remaining givers. Count recombinations separately from the original core.
2. Choose one ordered receiver panel from the first B using a reproducible order set before scoring. Keep that panel for every receiver and for both targets. Repeat with each eligible B as panel source to expose selection effects. Keep any model-facing schema identical across conditions. New panels or inputs require new predictions.
3. Obtain independent, locked forecasts for each matched B. For receiver i, compare its forecasts and those from the next receiver in a fixed cycle against **the same Dᵢ**. Use Bᵢ’s bandwidth and reference comparator for both scores. Swap both forecasts as a unit. Every B appears once matched and once mismatched. Use the opposite cycle as a sensitivity check. Exchanging X and Y tests target identity, a different intervention.
4. Report `Δ = MMD²(swapped B, Dᵢ) − MMD²(matched B, Dᵢ)` per target, the paired change in joint pass and assignment, valid denominators and failures. Positive Δ favors the correct receiver. Compare with methods that ignore B, ignore C or use B alone. Stratify by source, chemistry and panel choice. Check count depth and detection rates because the [kernel](../evaluation/mmd.py) uses log1p counts. A depth effect can resemble a donor effect.

**Toy acceptance.** Three receiver-specific constant profiles with exact matched forecasts give positive Δ after cycling. A fixed C-only predictor gives zero Δ. Swapping the same donor with itself, changing one panel in a cycle or crossing a split must fail validation. A missing forecast makes the affected comparison incomplete. Keep the missing assignment in the pass denominator.

### Stress-test B-only controls

Extend the M1 controls script with a separately labeled sensitivity table. Use [worker methods](../evaluation/worker.py) for rounded mean B, pooled Poisson B, Resample B and Poisson ABC. Add a B-only sampler drawing from the three blocks in a prespecified 3/3/2 allocation. Compare independent draws with the same draw repeated on both queries. Also shuffle the two 11-cell A blocks for Poisson ABC. Verify each method’s use of A, B and C.

- Freeze a list of 100 seeds. Use a reproducible stream per draw and query for the independent versions. Calling `resample-b` twice with the same B and seed yields identical predictions. Never pick a winning seed.
- First score every challenger against the original **single** B draw. Then hold forecasts fixed and vary the reference B draw across 100 seeds, shared by the two targets within a pair. Report per-pair pass frequency privately, changes relative to the frozen grader and rank sensitivity to the mean of 100 B losses. Compare every method with Stratified B under both rules. Keep alternative thresholds out of the official score.
- For uncertainty average seeds and repeated configurations within receiver. Show each receiver’s effect privately and aggregate leave-one-receiver-out ranges publicly. In a swap experiment a receiver appears as both the correct and wrong B. Remove its contributions in both roles and rebuild cycles for sensitivity, labeling any loss of eligibility. With three receivers, a deletion leaves only two. Keep such diagnostics descriptive.

**Proposed commands**

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_mts_minjun_receiver.py' -v
.venv/bin/python -m tools.mts_minjun_receiver --index runs/paired-core-review --output runs/m2-swaps
.venv/bin/python -m tools.mts_minjun_controls --seeds 100 --output runs/m2-baselines
```

**Handoff.** Give Anshul a matched-versus-swapped table with the locked configuration, shared coverage, missingness and control results. Keep donor-specific generalization claims on hold. Review matched effects under third-donor panels, target exchange, depth controls, shortcuts and independent donor splits before reconsidering that decision.

**Agent prompt for M2**

```text
Implement M2 from docs/mts-minjun.md in tools/mts_minjun_receiver.py,
tools/mts_minjun_controls.py and their matching tests only. Demonstrate
fixed giver, both queries, common receiver columns and fixed evaluation scale.
Test positive and null donor effects and independent versus shared B draws.
Keep the 100-seed sensitivity table separate from official scores. Stay
offline with synthetic or authorized development inputs. Return aggregate
checks and unresolved confounding. Do not change the grader or publish data.
```

## M3

**First comparison.** Run the [cortex audit](../tools/mtg_alignment.py) on verified M1 matches. The default command uses only metadata and visible anchors to plan the panels. The second command runs an exploratory offline control on the eligible subset.

```sh
.venv/bin/python -m tools.mtg_alignment --index runs/paired-core-review
.venv/bin/python -m tools.mtg_alignment --index runs/paired-core-review --copy-control
```

Compare the first eight C rows copied directly into receiver positions under aligned and shuffled giver order. Predict lower MMD² with aligned order. Hold the cells, genes, human B/D order, B bandwidth and draws fixed. Check that jointly permuting all columns preserves loss. Report the original and mean-of-100 joint rates alongside Stratified B for each giver. Use the same 64 three-way genes for both givers. This tests a positional shortcut. It cannot establish model ability or a donor effect. If the native receiver panel changes, keep native scores separate.

**Separate gene correspondence from panel choice.** Test whether limited overlap in the native RNA panels explains part of a transfer gap. Start with cortex, where the [MTG source](../alpha/sources/mtg.py) includes an author ortholog map. Keep the native track frozen.

**Existing inspection** starts with [the alpha feature layout](../alpha/README.md) and [Reader._panel](../alpha/export.py). The default 64 columns are chosen independently on each side, half by anchor detection and half by variation across anchor blocks. RNA columns belong to a particular source. Zeros outside that source’s block are unmeasured. Equal width does not establish correspondence.

```bash
git grep -n -E 'ortholog|source|feature_id' -- alpha/sources/mtg.py alpha/export.py
```

Use [the alignment planner](../evaluation/feature_alignment.py) for the initial overlap audit. The proposed `tools/mts_minjun_panels.py` and `tests/test_mts_minjun_panels.py` can build the separate model-facing track after review.

1. Per distinct support and direction report usable mappings on each side, shared one-to-one genes, shared fraction of 64, intersection over union of mapped genes and how many occur at the same column index. Show ambiguous, duplicated, empty and unavailable mappings separately. A name or case-insensitive symbol match is a diagnostic only. Use the author mapping to human symbols and verify uniqueness in every participating source. For other studies with no verified mapping record unavailable. Add no new cohorts or online lookups.
2. Freeze a separate version such as `mtg-ortholog-v1` with mapping provenance, checksum, feature selection, order, source release, exclusions and distinct request hashes. For matched cortex comparisons restrict to genes uniquely mapped in **both animals and human**. Pick 64 using the receiver’s B anchor statistics on the eligible genes, with deterministic ties. Use the identical human panel for both givers. Select no features on C, D, real redraws or model performance. With fewer than 64 eligible genes exclude and recount joint donor support.
3. Run the contrasts below on the common eligible subset using the same rows and seeds. Keep A/C consistent and B/D consistent. Regenerate all changed requests and B-derived controls. A comparison that changes D’s feature set also changes the measurement scale.

| Condition | Change | Interpretation |
|---|---|---|
| Native | Original independent columns | Frozen reference result |
| Shared genes, shuffled order | Fixed shared gene set, independently permuted giver columns with names and IDs moved together | Measures performance on the new gene set without positional alignment |
| Shared genes, same order | Undo only the giver permutation | Isolates positional convenience on identical measured genes |
| Common permutation | Reorder both sides together, including the evaluator’s D | Checks whether preferred column positions affect forecasts |

For a stronger control where all 64 native B genes map, leave B and D untouched and vary only the giver panel. Report how often this is feasible. Where D changes, compare within-track gains over controls and show raw MMD² separately. **Cross-assay** transfers retain native RNA, protein or accessibility features, availability masks and same-cell anchors. There is no RNA ortholog join between modalities.

**Toy acceptance and proposed commands.** Include duplicate symbols, one-to-many mappings, an empty key and unmapped features. A 63-gene intersection fails the 64-gene track. Replacing C or D must leave the selection unchanged. Permuting identical columns in a fixed forecast, B and D together must preserve MMD² within numeric tolerance.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_mts_minjun_panels.py' -v
.venv/bin/python -m tools.mts_minjun_panels --index runs/paired-core-review --output runs/m3-panels
```

**Handoff.** Give Anshul the version, eligible counts, panel invariants and tests for restoring output order. Bring Will an overlap table and a recommendation on whether a separate track is justified. The audit alone cannot attribute failures to gene alignment.

**Agent prompt for M3**

```text
Build the M3 overlap audit and versioned cortex panel proposal in
tools/mts_minjun_panels.py and tests/test_mts_minjun_panels.py only.
Verify source-local columns, unique existing orthologs, anchor-only rankings,
permutation controls and insufficient coverage. Preserve all native packets,
exclude cross-assay data from ortholog claims and report attrition. Use no
network, new studies, external inference or hidden outcome-based selection.
```

## M4

**Freeze the generalization analysis and turn the evidence into a paper.** Prioritize animal → human across tissues and cohorts. Before viewing new scores, record the hypothesis, one variable to change, matched variables, comparator, direction of the predicted effect, exclusions and a result that would weaken each claim. Mark analyses prompted by the December pilot as exploratory.

### Choose comparisons and count what is independent

| Question and prediction | Matched test | What could weaken it |
|---|---|---|
| Does animal information help across tissues? Expect gains over B-only when C conveys the target. | Cover all seven animal → human directions. Compare full A/B/C, B+C, shuffled correspondence and B-only on the same eligible cases. In cortex compare marmoset and rhesus within human receiver and contrast. | Gains vanish outside lung, after donor balancing or after matching gene panels. Different animal donors prevent a causal species claim. |
| Are cell states harder than broader cell types? | Keep the naive CD4 request and anchors fixed. Pair with activated CD4 versus CD14 monocytes in CITE-seq or CD8 T cells in multiome. The [candidate counts](reconstructed-tasks.md#marrow-cell-state-comparison) are 105 matched comparisons per RNA ↔ protein direction and 12 per RNA ↔ accessibility direction. | Only the B threshold changes while assignment accuracy holds steady. All four directions share three people. Keep directions separate. |
| Does a lung cohort change hurt transfer? | Test held-out human cohorts with their allocated animals. Separately audit human → human Tabula Sapiens to Travaglini and reverse. The [extension](reconstructed-tasks.md#two-separate-extensions) has 3,270 and 6,492 possible rotations respectively. | Chemistry and cohort move together. Flag possible donor overlap and label discrepancies. Human → human counts cannot increase animal → human coverage. |
| Can two anchors support paired prostate queries? | Audit three target pairs × three rotations per direction with two 10-cell anchor blocks. Use separate panel, prompt and grader checks for 20-cell supports. | The standard three-block selector cannot be reused unchanged. The 18 rotations are an extension with a different information budget. |

**Existing organizer feasibility commands** use the same local studies. They do not launch inference.

```bash
.venv/bin/python -m tools.audit_lung_bridge
.venv/bin/python -m tools.prostate_pairs
.venv/bin/python -m evaluation.splits runs/m4-single-folds
```

### Build folds for whole pairs

**Proposed** `tools/mts_minjun_folds.py` and `tests/test_mts_minjun_folds.py` extend [single-query folds](../evaluation/splits.py). Group biological donors across both roles, libraries and assays before assignment. Resolve documented donor aliases or exclude uncertain links. Keep both queries, matched comparisons and required template rotations together within each analysis. Remove conflicts and rerun all joint donor, spare-cell and pairing checks. Never split individual requests at random.

- Hold out lung, cortex and adipose in turn. For each human lung cohort reserve that cohort and the deterministic mouse subset. Exclude held donors everywhere in development. If a fold loses eligibility, record it and its reason. Report these as retrospective tests.
- Begin with the [inventory](../alpha/metadata/paired_core.csv). Animal → human has 4,292 pairs, including 4,083 lung pairs. Cover all tissues and directions before adding extra lung rotations. Show counts before and after every fold by family and direction, including distinct inputs, contrasts, templates, donors per side, hidden row sets and calibration-eligible groups.
- Across the full core, 43 inputs from the original pilot affect 62 pairs and 59 hidden row sets recur from that pilot. Report separate sensitivities excluding input overlap and excluding reference overlap. Recheck whole pairs and quotas. Record overlap with the 59-pair preview independently. Never substitute prior predictions.
- Leave spleen sealed through method selection. After an authorized lock, report its 36 mouse → human and 36 reverse **single-query** episodes separately, with three human receivers. It cannot supply paired pass rates.

**Toy acceptance.** Alias one donor across two marrow assays. A role reversal or assay change must never move that donor across a fold. Removing the third eligible donor drops the entire affected template. A shared request links all associated pairs for overlap accounting.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_mts_minjun_folds.py' -v
.venv/bin/python -m tools.mts_minjun_folds --index runs/paired-core-review --output runs/m4-paired-folds
.venv/bin/python -m unittest discover -s tests -p 'test_mts_minjun*.py' -v
```

### Grade locked results and draft the findings

1. Verify the roster, split, configuration, seeds, prediction locks and failures with Anshul. Reconcile assigned, valid and solved pairs. Report task-proportional pass over **all** attempts, then donor-balanced results. Average repeats per pair, pairs within receiver and contrast, contrasts within receiver, receivers within direction and directions within family. Weight families by assigned-pair share. Report invalid outputs, assignment errors and failures against B separately.
2. For raw MMD² count each distinct valid request once per model and trial. Also compare the identical subset valid for every model. Report coverage in each direction. Below 95% validity in any contributing direction withhold the aggregate rank. Keep one-trial pilots, differing output budgets and fresh trials labeled separately.
3. Compare each generation with the mean real-redraw loss against the same D. Report the descriptive share within 10% and separately the [direction-level test](../evaluation/README.md#ranking-and-statistical-decisions) on complete eligible predictions. Use generated loss minus 1.10 times mean real loss. Recheck both donor floors. Average within receiver and target, then across targets within receiver. Show leave-one-receiver-out ranges. Three to five receivers support descriptive results only. With six or more use 10,000 receiver resamples, sharing indices across systems, and the adjusted one-sided upper bound with tail probability 0.05 divided by all testable system–direction comparisons. Only a strictly negative upper bound supports the prespecified margin.
4. Return aggregate hidden results to Anshul by condition and probe budget after all relevant outputs lock. Compare feedback with blind and fixed controls at equal cost. Keep practice gains separate from hidden performance. Record uncertainty from receiver variation separately from repeat variability. Preserve null results and annotate technical confounding.
5. Draft the task-flow table, exclusion ledger, model coverage and pass table, species/tissue/assay figure, donor sensitivity panel and limitations. State which findings support cross-domain transfer and which only support target recognition. A reproducible receiver effect motivates later personalized measurement studies. This retrospective benchmark cannot establish treatment benefit or prospective patient performance. Document AI assistance and give Will an anonymous draft with a reproducible command and denominator for every figure.

**Handoff.** Anshul reviews replay and coverage. Minjun signs off on biological comparability, controls, uncertainty and the interpretation of each figure. Bring Will the strongest supported claim, its strongest alternative explanation and any scope decision still needed.

**Agent prompt for M4**

```text
Implement the M4 paired fold audit in tools/mts_minjun_folds.py and
tests/test_mts_minjun_folds.py. Return a proposed biological analysis table
with hypotheses, denominators, attrition and counterexamples. Check donor
aliases, pilot overlap, whole-pair exclusions and the three-donor floor.
Use existing development studies only. Keep extension counts separate,
confirmation sealed and all work offline. Supply aggregate results or mark
measured checks pending. Do not edit the manuscript or launch inference.
```
