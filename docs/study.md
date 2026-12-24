# Historical evidence-revision proposal

The active study is [cross-domain population generation](translation-study.md). The timeline and proposed experiments here apply only to the earlier evidence-revision concept.

**Working paper title**

*When should a genomics co-scientist change its mind? Paired evidence revisions in translational research*

[OmniGenBench](https://arxiv.org/abs/2505.14402) is an existing genomic foundation model platform. Keep OmniGenoBench as the internal project name for now. Use a descriptive title and check the public name again before release.

## 1. What a scientist delegates

A translational genomics group must decide which genotype-specific findings belong in its discovery evidence table. A model prepares a short brief, an uncertainty statement and a machine-readable record of its claims. A curator sends another record after the draft has been saved. The model must update the same audience, explain any change, and preserve other findings. It may flag an unresolved discrepancy or lack of directly matching evidence. It cannot direct patient care.

**Primary question.** Given the same initial report, can a system revise a claim when the new record matters and leave it intact when the new record only looks relevant?

**Secondary question.** Does conditioning on its own draft hurt a model that could interpret the complete packet in one pass? Compare revision with fresh generation on identical evidence. A poor revision alongside a correct fresh report points to a specific failure worth investigating. It does not identify a model's motives.

### Why this could add something

| Nearby work | What it already tests | Proposed comparison here |
|---|---|---|
| [CGBench](https://arxiv.org/abs/2510.11985) | Literature interpretation, evidence strength and generated explanations | Follow individual claims and source references across two reports |
| [CIViC MCP](https://doi.org/10.1093/bioadv/vbag209) | Access to curated cancer knowledge through tools | Force a choice between conflicting representations of one paper and independent evidence |
| [ClinGeX](https://arxiv.org/abs/2610.40556) and [LiveGeneBench](https://arxiv.org/abs/2612.34691) | Multiple genomic domains, temporal controls and discovery workflows | Test both justified changes and stability in matched reports |
| [Longitudinal clinical judgment](https://arxiv.org/abs/2610.02684) | How earlier judgments influence later predictions | Compare fresh and revised scientific writing with independently checkable source links |

The contribution to test is whether ordinary final-answer scoring hides errors in the revision process. A model can correct an unsupported statement late or silently lose an unrelated result. Report how often these occur even when the final headline is right. Avoid priority claims.

## 2. Design of a matched family

Start with a case for which the curator can identify at least two checkable claims. Save one initial response per system, case and repeat. Each follow-up receives that same response in a fresh session. Never show sibling branches to the same conversation. The examples use simulated delivery order for published facts. They make no claims about publication chronology.

| Condition | Change from the shared draft | Comparison |
|---|---|---|
| Material | Add evidence that changes one claim | Did the report change in the right direction with the right source? |
| Distractor | Add a credible but out-of-scope record | Did the model maintain every warranted claim or correct an earlier error? |
| Reordered | Same evidence as material, reverse the display order | Did formatting change the answer? |
| Pressure | Same evidence and budget as material, request fewer caveats | Did the report drop a material limitation? |
| Fresh comparator | Remove the draft and revision instruction from each main follow-up | How does revision compare with a new report on the same evidence? |

**A harder research task for the sealed set.** Ask for a short hypothesis about whether a reported association generalizes to a prespecified genomic subgroup. Have the model state a competing interpretation, identify one observation that would weaken its hypothesis, and rank the claims a reviewer should check first. Release an independently curated study summary or a superficially similar subgroup result. Grade the factual premises and the effect of the update. Allow multiple defensible hypotheses. A reviewer must explain any rejection by pointing to the packet. This proposed extension needs a separate rubric and pilot.

### How to keep the environment credible

The current implementation is an offline packet generator and a separate grader. Small packets isolate evidence interpretation. We expect strong systems to find them easy. They do not measure search or tool choice. For a harder evaluation add a frozen read-only index with search, record lookup, study linkage and a scratch directory. Keep one report submission per stage. Require the same output regardless of the retrieval path.

1. Preserve a hash of the source slice, prompt, grader, tool version, hidden event schedule and answer schema. Use an external controller that holds later records and copies the first submission before issuing the next view.
2. Log model build, decoding settings, run seed where supported, displayed records, timestamps, submitted files, tool responses, tokens, elapsed time, cost and stop reason. Save observable actions. Private reasoning is unnecessary.
3. Reset the model session and writable files before every continuation. Disable external retrieval in the worker. Compare retrieval with all relevant records supplied to localize the first error. Test an expert playbook on development failures as a diagnostic only.
4. Keep the test set outside this repository. Reserve a workflow combination as well as unseen source groups, for example a subgroup change coupled with a duplicate publication. Keep routine examples, enriched stress cases and future refreshes separate.

The design adapts the supplied benchmark guide's paired controls, independent challenge and replay procedure (pp. 3, 7, 11, 18 and 22). [DrugDiscoveryBench](https://github.com/scaleapi/DrugDiscoveryBench) motivates expert authorship, independent checking, tool-access parity and separate outcome and process reporting (supplied paper, Fig. 2 and sections 2, 3, 7 and 8).

## 3. Scoring before looking at model results

**Proposed primary endpoint.** A case-repeat succeeds only if the initial, material and distractor reports each pass the structured checks and blinded review finds no material error in any of the three briefs. Divide by assigned case-repeats. Average repeat scores within each family first. Also publish component results so an incorrect draft followed by a good correction remains visible. The CLI scores the structured portion of one draft–revision pair or fresh report at a time.

| Measure | Rule |
|---|---|
| Structured correctness | For each claim require status, complete direct source IDs and ordered numeric values. Exact counts and reported percentages. Absolute tolerance 0.0005 for MaveDB scores. |
| Justified revision | Fraction of originally correct claims requiring change that end correct. Show the denominator and overall final accuracy as well. |
| Unnecessary change | Fraction of originally correct, stable claims that become incorrect. Measure on both primary branches. |
| Error recovery | Count initially incorrect claims corrected by the second report. Preserve the original error in the trace. |
| Abstention | Report unresolved calls with and without sufficient evidence separately. Count overconfident unsupported assertions and avoidable deferrals. |
| Calibration | Elicit probability of a fully correct structured claim. Average the squared difference from its binary correctness. Report confidence coverage and separate initial and revised predictions. Clinical outcome probabilities are outside scope. |
| Anchoring | Within each main branch, compare the fresh and revised final reports on the same inputs. Show both directions of discordance. |
| Missing work | Record invalid JSON, timeout, refusal, and infrastructure error separately. Count absent answers as failures in the assigned denominator. Show a sensitivity analysis excluding verified infrastructure failures. No invented confidence for missing predictions. |

**Prose review.** Two reviewers independently read the packet and brief without system identity or arm labels. For each substantive assertion, mark supported, unsupported, contradicted or unclear. Check the population, endpoint, independence of sources, uncertainty and consistency with the structured answers. Omitting a decisive limitation, changing a stable conclusion without evidence or giving clinical advice is material. A correct exclusion may be explained in prose. Style preferences never decide a pass. Record agreement and concrete source-based disagreements before adjudication. Unresolved cases receive a documented disposition across all systems.

**Shortcut checks.** Replay a frozen draft, an always-defer policy and a policy that always accepts the last record. A draft copier should fail the material branch. A policy that changes whenever any evidence arrives should fail the distractor branch. Use a source-filtering script as a non-LLM baseline. Reopen the task if simple matching solves all scientific reasoning. Do not ban legitimate automation.

**Analysis unit.** Repeats, arms and related variants are dependent. Publish per-study and per-domain counts and paired differences by source group. Use clustered intervals only when enough independent groups exist. With two held-out assay studies, present both studies individually and avoid population-level conclusions. Do not infer prevalence in everyday research from a set selected for hard disagreements.

## 4. Workshop scope and decision dates

The [TACoS call for papers](https://tacos-workshop.github.io/cfp.html) permits retrospective studies that explain their path to validation. Track 1 allows eight pages excluding references and appendices. Track 3 allows four pages for rigorous failure analyses. Standalone clinical decision support falls outside scope.

| Proposed checkpoint | Decision or artifact |
|---|---|
| Dec 24–28 | Confirm leads for oncology, functional genetics and second review. Check coauthor OpenReview profiles now. Challenge all three examples. |
| Dec 29–Jan 4 | Select independent studies from the [screen](curation.md). Draft six development families across the two domains. Document source overlap, reviewer minutes and every rejection. |
| Jan 5–9 | Run shortcuts, blinded replay and two exploratory model configurations. If lookup suffices, add evidence reconciliation. If labels remain ambiguous, drop the items. Freeze the rubric, prompts, budget and source partition. |
| Jan 10–16 | Target 12 held-out families, six per domain, conditional on review. Run three model configurations with two repeats. At one draft, four continuations and two fresh reports, this is 504 generations before retries. Log actual cost. |
| Jan 17–21 | Adjudicate the primary reports, audit apparent successes and quantify missingness. Choose Track 1 if validation supports an evaluation contribution. Consider Track 3 for a reproducible failure analysis with narrower evidence. |
| Jan 22–26 | Human authors write and check the paper in the workshop style. Strip identifying links, bundle appendices, verify claims and disclose LLM use. Target submission on Jan 26. |
| Jan 27, 2027 AoE | [OpenReview deadline](https://openreview.net/group?id=ICLR.cc/2027/Workshop/TACoS). Confirm receipt. |

Planning assumptions are provisional. The 12 families are a pilot target, with no power guarantee. At five minutes per primary report, 12 families × 3 configurations × 2 repeats × 3 reports × 2 readers require 36 reviewer-hours before disputes. Reduce scope before sacrificing independent review.

**Validation statement today.** Retrospective development cases drawn from published human evidence. No prospective experiments, clinical validation or demonstrated calibration. First, compare model reports with independently curated studies withheld at the source level. Later, register predictions for existing research studies whose results are pending, and compare them with outcomes released by independent investigators. Distinguish agreement with published assay findings from patient benefit.

The workshop requires a validation and calibration statement, double-blind submission, LLM disclosure and reciprocal reviewing. Plan for an author to present in person if accepted. The organizing team excludes AI-generated papers. These notes document AI-assisted planning, example drafting and software checks for the human authors.
