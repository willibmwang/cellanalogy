# CellAnalogy

**[Live leaderboard ↗](https://willibmwang.github.io/cellanalogy/)** · **[Overleaf project ↗](https://www.overleaf.com/project/6b2e013e75e6ed117c8ce451)** (team access) · **[Ankh Labs MTS next steps](https://github.com/willibmwang/cellanalogy?tab=contributing-ov-file#ankh-labs-mts-next-steps)**

**CellAnalogy tests whether models can generate single-cell measurements across species, donors and assays.** Does observing an animal cell population help predict its counterpart in a human donor? Can RNA measurements reveal how a missing population would look on a surface-protein panel? We also test whether feedback on the observed populations improves predictions at fixed cost.

[How the task works](#a-is-to-b-as-c-is-to-d) · [Cross-modal translation](#how-do-we-translate-across-modalities) · [Pilot results](#most-recent-results-live) · [Manuscript](#manuscript) · [Core inventory](alpha/metadata/paired_core.csv) · [Reproduce the index](#reproduce-the-index) · [Study decisions](docs/translation-study.md) · [Evaluation protocol](evaluation/README.md)

## Main benchmark

**10,556 paired development tasks** are indexed from the [alpha-003 release](alpha/releases/alpha-003.json). Each task contains two isolated generation requests on identical anchors. The same request can appear in several pairs. The [offline index builder](tools/paired_core.py) verified **15,804 distinct serialized inputs** across 21,112 slots. Evaluation of the full core is pending.

| Transfer | Directions | Target contrasts | Paired tasks | Distinct inputs |
|---|---:|---:|---:|---:|
| **Animal → human** | **7** | **94** | **4,292** | **6,922** |
| Human → animal | 7 | 83 | 3,749 | 6,156 |
| Animal → animal | 4 | 27 | 139 | 278 |
| Cross-assay in human marrow | 4 | 24 | 2,376 | 2,448 |
| **Core total** | **22** | **228** | **10,556** | **15,804** |

A **contrast** is one transfer direction and one unordered pair of target labels. [Matching both targets before rotating donors](docs/reconstructed-tasks.md#capacity-under-the-real-cell-eligibility-rule) increased coverage from **123 to 228 contrasts** with the same cells. Choosing three anchors gives 2,509 templates. Rotating eligible donors yields the 10,556 pairs. The core covers 46 target labels and 52 study donors. It reuses 428 sets of eight hidden rows. Report donor counts alongside task counts.

### A is to B as C is to D

**Given mouse T cells, can a model generate T-cell profiles that resemble those of one particular human donor?** In the diagram, the model can compare B cells, natural killer cells and monocytes across both species. It must decide which differences between mouse and human also apply to T cells.

![The model sees 32 mouse anchor cells in A, 32 human anchor cells in B and 16 mouse T cells in C. It generates eight human T-cell profiles. Only the evaluator sees the eight real human T cells.](docs/figures/abcd.png)

The diagram shows one request. [Vector PDF](docs/figures/abcd.pdf) · [Editable source](tools/abcd.py)

| Population | Giver · where the target is observed | Receiver · where the target is missing |
|---|---|---|
| Three shared populations called **anchors** | **A** · 32 cells in blocks of 11, 11 and 10 | **B** · 32 cells in the same population order |
| One new population | **C** · 16 cells of a fourth type | The model generates eight profiles. The evaluator compares them with **D**, eight hidden real cells. |

Each **paired task** contains two independent requests with identical A and B. Only C changes. In one adipose tissue task, the anchors are macrophages, monocytes and endothelial cells. The first request supplies mouse adipocytes and the second supplies mouse preadipocytes. Can the model generate both populations for the same human donor?

The [model input](evaluation/protocol.py) includes tissue, species, assay, feature names and anchor block sizes. Cell-type labels, donor identifiers and D stay hidden. A frozen model receives A/B/C together. A fitted method learns from A/B alone and commits before seeing C. The target is unseen on the receiver side **within the task**. Pretraining exposure is unknown.

#### How do we translate across modalities?

Across species, A and B correspond by cell type. There is no individual human cell paired with a particular mouse cell. In [human bone marrow](https://proceedings.mlr.press/v176/lance22a.html), each row of A and the corresponding row of B measure **the same cell in two different ways**.

| Assay | Translation in both directions | [Pairs per direction](alpha/metadata/paired_core.csv) |
|---|---|---:|
| [CITE-seq](https://www.nature.com/articles/nmeth.4380) | RNA transcript counts ↔ antibody tag counts measuring surface proteins | 1,008 |
| Multiome | RNA transcript counts ↔ ATAC counts measuring accessibility of DNA regions | 180 |

**For example, predict surface proteins from RNA.** In one marrow task, A contains RNA profiles from 11 CD14+ monocytes, 11 natural killer cells and 10 transitional B cells. B contains the protein measurements for those same 32 cells. Now change only C.

| Request | RNA shown in C | What to generate using B’s protein panel |
|---|---|---|
| 1 | 16 activated CD4+ T cells | Eight activated CD4+ T-cell profiles |
| 2 | 16 naive CD4+ T cells | Eight naive CD4+ T-cell profiles |

The labels above are for the reader. **Neither CD4+ state appears in the anchors.** All cells in this task come from one donor and batch, but C and D contain different cells. The model predicts a fresh sample from the target population. There is no row-by-row answer key for C.

Both assays also run in reverse, with RNA as the output. [CITE-seq and Multiome](alpha/README.md#sampling-and-interpretation) sample different cells from the same three people, so the core excludes direct protein ↔ accessibility transfer.

[Task eligibility](docs/reconstructed-tasks.md#capacity-under-the-real-cell-eligibility-rule) requires at least three donors per side who each support all three anchors and both targets. Each target also needs eight unused receiver cells for real-cell comparisons.

#### What generalization gap must the model overcome?

**The missing piece is the combination of population and domain.** B shows how the receiver looks for other populations. C shows the target in the giver. The model must use the relationship between A and B to decide which differences in C should survive the transfer.

- **A perfect fit on the anchors can fail on a new cell type.** A relationship between RNA and protein counts that holds for monocytes, natural killer cells and B cells may change in T cells. Which differences between activated and naive T cells will still be detectable on this donor’s protein panel?
- **The columns change meaning.** A and C share 64 features. B, the generated profiles and D use the [receiver’s 64 features](alpha/export.py) in the same order. We select features from the anchors alone, so a marker specific to the target can be missing. Even for RNA → RNA, animal and human panels in the pilot shared a median of just 14 feature names after ignoring case.
- **The average cell can be misleading.** Suppose half the cells have counts (8, 0) for two markers and half have (0, 8). Generating (4, 4) in every row gets both means exactly right but invents co-expression in every cell. Eight generated cells must capture variation, and the eight real cells are themselves a small sample.

#### What does a passing score establish?

The evaluator compares each generated **8 × 64 matrix of nonnegative integer counts** with both hidden populations using [squared maximum mean discrepancy (MMD²)](evaluation/mmd.py). Lower values indicate closer agreement between sets of cells. Row order does not matter.

A [pair passes](docs/paired-batch.md#reading-the-scorecard) when both outputs are valid, the correct assignment has lower average MMD² than swapping them, and **each** prediction beats a fixed draw of eight cells from B. Identical predictions tie on the swap test and fail. We also compare that loss with the MMD² between two real samples of the same population.

**What the [pilot](leaderboard/results.json) showed.** GPT-6.3 Astra returned valid outputs for every request. It solved **21/23** human donor pairs, **8/24** animal → human pairs and **4/12** cross-assay pairs. Tissues, targets and feature alignment differ across groups, so these scores alone cannot isolate the effect of changing species or assay.

On the human donor tasks, both sides use the same genes in the same order. Simply copying the first eight cells of C solved [19/23 pairs](#minjun) without looking at the receiver.

**Does the model learn something specific to this person?** That is the question for personalized medicine. The [planned donor test](docs/mts-minjun.md#m2) keeps the giver, target and hidden reference fixed. We swap in another donor’s anchors and measure whether the prediction gets worse.

### What belongs in each evaluation?

| Collection | Status and use |
|---|---|
| [Development atlas](alpha/metadata/README.md#task-atlas) | 49,837 cells and nuclei, 62 study donors, 79 cell-type labels and 24,190 single-query episodes across 24 directions. This is the source pool. |
| [Original frontier pilot](docs/frontier-pilot.md) | Completed for six retained models on 101 single-query tasks each. It contains no fixed-anchor target pairs. |
| [Reconstructed preview](docs/paired-batch.md) | Astra 6.3 and Opus 5.6 completed one development trial each on 59 pairs, including 23 human donor controls outside the core. The [scorecard](docs/paired-batch.md#reading-the-scorecard) reanalyzes the same 118 inputs per model. |
| [Modal open-weight pilot](docs/modal-pilot.md) | Seven shared models and ten dedicated models completed the same 59 pairs with provider-default output limits. |
| [Extensions](docs/reconstructed-tasks.md#two-separate-extensions) | Human lung across cohorts (9,762 possible rotations) and two-anchor prostate (18). Report separately. Chemistry changes with lung cohort, and prostate changes the anchor budget. |
| [Spleen confirmation](docs/spleen.md) | 36 mouse → human single-query episodes and 36 reverse episodes in previously unused donors. Keep sealed through method selection. |

These collections overlap or use different units. Their counts cannot be summed into a sample size. Previous [baseline results](evaluation/results/mmd/README.md) and [feedback experiments](evaluation/rehearsal/V2.md) describe earlier designs.

## Most recent results (live)

[Explore the interactive leaderboard](https://willibmwang.github.io/cellanalogy/) · [Download aggregate results](https://willibmwang.github.io/cellanalogy/results.json) · [Scoring rules](docs/paired-batch.md#reading-the-scorecard)

**December 25, 2026 · 19 models · 59 pairs per model · One trial.** GPT-6.3 Astra solved 33 pairs (55.93%), followed by Claude Opus 5.6 with 20 (33.90%). GPT-OSS 120B and Muse Spark Open 816B tied with 13 each (22.03%).

The leaderboard orders models by observed pass rate. Only Astra met the [ranking requirement](docs/paired-batch.md#reading-the-scorecard) of at least 95% valid outputs in every transfer direction. Astra and Opus had a 4,096-token output limit. The 17 Modal models used provider defaults.

<details>
<summary>How to update the leaderboard</summary>

Preview the [site](leaderboard/) at <http://localhost:8000/> with `python3 -m http.server 8000 --bind 127.0.0.1 --directory leaderboard`. A checkout includes the published aggregates.

On the organizer host, rebuild this pilot with `python3 -m tools.export_leaderboard` and verify it with `python3 -m tools.export_leaderboard --check`. Review [results.json](leaderboard/results.json) before committing. For a new trial or roster, update the [exporter](tools/export_leaderboard.py), [checks](tests/test_export_leaderboard.py), date and pilot summary together. [GitHub Pages](.github/workflows/leaderboard.yml) publishes only `leaderboard/` after changes there reach `main`. Keep all individual predictions and scorecards private.

</details>

## Ankh Labs MTS next steps

**First pull requests due December 29, 2026. Team review December 30.** Start with the task in your row. Each playbook includes a prompt for each later task, tests, expected outputs and the evidence to send your reviewer.

| Owner | First PR | Review partner | Detailed instructions |
|---|---|---|---|
| [Anshul · MTS 1](#anshul) | **A1** Explain every failed pair and replay one agent decision sequence. | Minjun checks the scoring math. | [Environment and evaluation playbook](docs/mts-anshul.md) |
| [Minjun · MTS 2](#minjun) | **M1** Match cortex tasks across two animal sources and measure the copying shortcut. | Anshul checks the joins and data isolation. | [Biological validation playbook](docs/mts-minjun.md) |
| [Will · Research lead](#will) | Decide which scientific claims the evidence supports and which comparisons to fund. | Both MTS bring a joint recommendation. | [Study decisions](docs/translation-study.md) |

[Setup](#start-from-a-clean-checkout) · [Anshul’s agent prompt](#anshul) · [Minjun’s agent prompt](#minjun) · [Handoff and meeting](#first-joint-check) · [PR checklist](#pull-request-checklist) · [January plan](#joint-review-and-decision-to-scale)

### What the pilot taught us

The [paired preview](docs/paired-batch.md) asks whether models can predict the correct cell populations. The next experiments must also distinguish failure to deliver a prediction from failure to transfer biology.

| Finding from the December pilot | Consequence for the next experiment |
|---|---|
| Six of eight zero-scoring models returned no complete pairs. Across all 17 Modal models, 200 of 1,003 assigned pairs had two valid matrices. Of those, 169 matched the correct targets and 56 also beat Resample B on both. | **Anshul** reports request completion, pair validity, target matching and joint pass separately. Keep all assigned pairs in the headline denominator. |
| Taking the first eight C rows passed 19 of 23 human donor pairs. In 11 of GPT-OSS’s 13 passes, both forecasts equaled those first eight rows exactly. | **Minjun** runs copy controls and tests whether changing only the receiver changes which prediction fits best. Exact equality identifies a shortcut without establishing intent. |
| The human donor control uses the same 64 columns on both sides. The animal → human pairs shared a median of just 14 names after case folding. | **Minjun** separates feature alignment from biological transfer. Name overlap alone cannot establish orthology. |
| A model can choose a better practice rule on A/B and still produce worse predictions against D. | **Anshul** compares feedback with blind selection at equal cost and records the chosen rule before observing either C. |

### Start from a clean checkout

Use Python 3.11–3.13. Run the commands from the repository root in a POSIX shell. If you already have a checkout, keep any local work and skip cloning. Create your role branch once from an up-to-date `main`. Use separate checkouts if both agents run on one computer.

```bash
git clone https://github.com/willibmwang/cellanalogy.git
cd cellanalogy
git status --short --branch
python3 --version
```

**Run your row first.** The [starter](tools/mts_start.py) needs no API keys, Modal account, cell matrices or provider calls. It runs existing tests and returns a nonzero exit code on failures or skips.

| Role | Standard library only | With scientific dependencies |
|---|---|---|
| Anshul | `python3 -m tools.mts_start anshul` | `.venv/bin/python -m tools.mts_start anshul --full` |
| Minjun | `python3 -m tools.mts_start minjun` | `.venv/bin/python -m tools.mts_start minjun --full` |

To run `--full`, install the [alpha dependencies](alpha/requirements.txt) once in a project environment. Reuse an existing compatible environment if available.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r alpha/requirements.txt
. .venv/bin/activate
```

**Give your agent one task.** Open your checkout in the coding agent. Use the kickoff block under your name or print a task prompt directly from your playbook. Pick your row. Create the named branch once from `main`, or switch to it if it already exists. On macOS, append `| pbcopy` to the prompt command to copy just the instructions.

| Owner | First branch | Print the prompt without running tests |
|---|---|---|
| Anshul | `git switch -c mts/anshul-replay` | `python3 -m tools.mts_start anshul --prompt A1` |
| Minjun | `git switch -c mts/minjun-cortex` | `python3 -m tools.mts_start minjun --prompt M1` |

Paste the output into a new agent session. Ask it to show a diff and test results. Review those before moving on. For later tasks, substitute `A2`, `A3`, `A4` or `M2`, `M3`, `M4`. A4 is an optional proposal.

- **Check your output.** Both roles should see 10,556 pairs, 21,112 slots and 15,804 distinct requests. At this revision, Anshul has 16 basic tests and 75 with `--full`. Minjun has 8 and 41 respectively. Anshul’s full check replays a tiny two-column A/B example twice and prints choices at 1, 2 and 4 probes. The measured output width stays 64. Minjun should see 24 marmoset and 33 rhesus cortex pairs before matching.
- **Separate the coding agent from the evaluated model.** Give a coding agent the checkout, a prompt below and synthetic examples. Keep credentials, private inputs, cell rows, linkage files, predictions and logs out of its context and out of Git. Use the [organizer workflow](#reproduce-the-index) for measured data. Return reviewed aggregates only.
- **If you lack the private files**, ship the code, synthetic tests, expected counts and one organizer command. Label measured checks `pending`. The public CSV cannot prove a row-level match. A skipped test is not a pass.
- **Scope for both first PRs.** Work offline on development tasks. Preserve the original runs, packet order, scorer and [spleen confirmation split](docs/spleen.md). No API submissions, cloud deployments, new cohorts or model training. Existing commands are labeled in the playbooks. Proposed commands become acceptance tests for the code you write.

### Will

The primary question is whether animal observations help predict a human donor’s cells across tissues and cohorts. The second question is whether feedback improves hidden performance at fixed cost. Anshul and Minjun own implementation, daily decisions, cross-review, analysis and first drafts. Escalate a change to scope, success criteria, spending or scientific claims with one recommendation, supporting evidence and its cost. Will makes those decisions and signs off on the paper.

### Anshul

**Own the environment, inference reliability and scorer.** [Open the full tutorial](docs/mts-anshul.md). Paste this block into your agent from the checkout. Start with A1.

```text
Work in CellAnalogy as Anshul, MTS 1. Read README.md from "Ankh Labs MTS
next steps" through "Reporting rules", then docs/mts-anshul.md section A1.
Check git status first. Create mts/anshul-replay from main if needed. Preserve
others' work. Leave commits, pushes and PR submission to me.
Run python3 -m tools.mts_start anshul and the --full version with the project
environment. Implement A1 only. Start with a failing synthetic test for each
scoring edge case. Build an independent calculation of the three pass conditions,
account for every assigned pair, and replay four distinct probes plus one
commitment from A/B. Test that hidden changes cannot affect earlier decisions.
Use tools/mts_anshul_replay.py, tests/test_mts_anshul_replay.py and
docs/mts-anshul-audit.md. Leave the frozen grader, measured data, old results
and Minjun's files alone.
Use synthetic fixtures. No provider calls, credentials, uploads or deployments.
Return a PR-ready diff, exact commands, observed vs expected results, skipped
checks, and a five-minute demo for Minjun. Stop after A1 for review.
```

| Task | Work in order | Evidence to hand off |
|---|---|---|
| [A1 · Audit and replay](docs/mts-anshul.md#a1) | Work the [numeric example](#first-joint-check) by hand. Test swaps, ties, missing results and one-sided gains. Reconcile the five outcomes below. Capture one trace and show that tampering fails. | Dec 29 PR with an independent grader check, regression tests, reproducible toy trace and a count of each failure type. |
| [A2 · Inference reliability](docs/mts-anshul.md#a2) | Separate invalid matrices, length stops, network timeouts and server failures. Test strict schema enforcement, startup checks, bounded streaming, a pause on repeated service failure and duplicate prevention using simulated responses. | A tested failure policy, matched-budget comparison plan, usage estimate and decision on readiness. Preserve failed pilot attempts. |
| [A3 · Feedback experiment](docs/mts-anshul.md#a3) | Retain eight choices. Compare blind, distribution and specificity feedback on identical supports and seeds. Lock choices at 1, 2 and 4 probes. Verify all requests can be mapped back to their pairs in the full index. | Private replay and locked predictions for Minjun. Report hidden loss, joint pass, completion, tokens and cost by condition. Draft the environment and agent results. |
| [A4 · Future function track](docs/mts-anshul.md#a4) | Specify how an agent could commit a prediction function on A/B before C. Describe the interface, isolation tests, resource limits and comparable scoring. | Design note only. Keep the January eight-choice experiment fixed. |

**A1 reconciliation target.** Each assigned Modal model-pair belongs in exactly one row. Count valid outputs within a pair first, then test correct assignment, then require both wins over the seeded B control. These totals exclude the two native API models and all service checks.

| Outcome | Count |
|---|---:|
| Neither output valid | 577 |
| Exactly one valid | 226 |
| Both valid, assignment wrong or tied | 31 |
| Correct assignment, at least one target failed to beat B | 113 |
| Joint pass | 56 |
| **All assigned** | **1,003** |

### Minjun

**Own biological validity, controls, private grading and statistics.** [Open the full tutorial](docs/mts-minjun.md). Paste this block into your agent from the checkout. Start with M1.

```text
Work in CellAnalogy as Minjun, MTS 2. Read README.md from "Ankh Labs MTS
next steps" through "Reporting rules", then docs/mts-minjun.md section M1.
Check git status first. Create mts/minjun-cortex from main if needed. Preserve
others' work. Leave commits, pushes and PR submission to me.
Run python3 -m tools.mts_start minjun and the --full version with the project
environment. Implement M1 only. Start with a three-receiver synthetic fixture.
Match marmoset and rhesus pairs to identical human anchors, ordered targets,
references and receiver features. Reject ambiguous joins, leakage and donor
shortfalls. Explain the biology of all six candidate contrasts and count exclusions.
Implement the first-eight and sampled C controls as separate analyses on the
59-pair preview. Keep both weighting schemes explicit. Do not change pilot scores.
Work in tools/mts_minjun*, tests/test_mts_minjun* and the biological review note.
Use synthetic fixtures. No private records, confirmation data, new studies or APIs.
Return a PR-ready diff, exact commands, tests, aggregate counts, exclusions,
pending organizer checks and a demo for Anshul. Stop after M1 for review.
```

| Task | Work in order | Evidence to hand off |
|---|---|---|
| [M1 · Match cortex and test copying](docs/mts-minjun.md#m1) | Rebuild a case from two givers and one human receiver. Test invalid joins and donor attrition. Explain the [six target contrasts](docs/reconstructed-tasks.md#cortex-giver-comparison). Reproduce the shortcut on the separate preview. | Dec 29 PR with matcher, synthetic fixtures, exclusion ledger in aggregate, control tests and biological rationale. |
| [M2 · Test donor specificity](docs/mts-minjun.md#m2) | Hold the cell type and comparison panel fixed. Compare predictions with the correct and exchanged receivers. Check sensitivity to repeated B draws while keeping original scores intact. | A donor-level comparison with a control that ignores the receiver, eligible sample size and uncertainty. State which personalization claims survive. |
| [M3 · Test feature alignment](docs/mts-minjun.md#m3) | Measure name overlap, verify gene mappings and define a separate ortholog-aligned RNA comparison alongside the original panels. Hold receivers fixed, track lost coverage and handle protein and accessibility separately. | A versioned mapping audit, exclusion counts and matched evaluation plan. Avoid deriving features from hidden D. |
| [M4 · Extend and generalize](docs/mts-minjun.md#m4) | Cover the seven animal → human directions before adding lung rotations. Define marrow cell-state contrasts and holdouts by tissue and cohort. Keep lung and two-anchor prostate extensions distinct. | Frozen task definitions, donor-disjoint split checks, prior difficulty hypotheses, statistical analysis and draft biological results. |

**M1 replication targets.** The 23 aligned human pairs are controls outside the core. Deterministic copying and repeated sampling answer different questions. Keep all of these out of the model leaderboard.

| Prediction rule | Roster and aggregation | Expected result |
|---|---|---:|
| Use the first eight rows of each C | Human donor pairs, equal weight | 19/23 |
| Sample eight rows of each C, 100 repetitions | Same 23 pairs, equal weight | 81.35% |
| Same sampled predictions | Same 23 pairs, balance donors then directions | 84.63% |
| Sample C for aligned human queries and independently sample B elsewhere | All 59 pairs, equal weight | 42.44% |
| Independently sample B for each query | All 59 pairs, equal weight | 16.86% |
| Sample unused real receiver cells of the correct types | All 59 pairs, equal weight | 96.78% |

### First joint check

**December 29** · Open A1 and M1 as separate pull requests. Assign each other as reviewers. Both demos must work on synthetic inputs from a fresh checkout. Include an organizer checklist for anything that depends on private data.

**December 30** · Bring one example all the way from matching to a verdict. Use this agenda even if the organizer checks are pending.

1. **Minjun demonstrates the join (5 min).** Start with three invented human receivers and three donors per animal species. For one receiver, show the two lines below. Both lines share ordered human B, the same 64 receiver features and the same D₁ and D₂ sets. Only the animal side changes. Now change one B row in one species. Show why that match is lost and why the two remaining receivers cannot support this template.
2. **Anshul demonstrates replay (5 min).** Run the [A1 demo](docs/mts-anshul.md#a1) with seed 11. Show one selection at each of 1, 2 and 4 probes. Change C and D, rerun and verify identical decisions before commitment. Alter one logged action and show that replay rejects it. Finally, remove one answer and verify the pair remains in the denominator.
3. **Cross-check one score (5 min).** Minjun computes the example below before Anshul reveals the scorer’s verdict. Anshul independently checks Minjun’s donor intersections and that no mapping reaches a worker. Run the other person’s synthetic test and leave the command and result in the review.
4. **Bring Will a decision (5 min).** Give the proposed comparison, what the controls let us claim, one unresolved risk, the next experiment and its cost. Mark each check passed, failed or pending. Keep uncertain directions visible.

**Private handoff for M1 and A3.** Minjun’s proposed `runs/m1-cortex/comparison.jsonl` has two rows per matched comparison. These illustrative strings stand in for full `request_sha256` values from `components.jsonl`. Keep the `first` and `second` order from `pairs.jsonl` for targets X and Y.

```jsonl
{"comparison_id":"toy-01","giver":"mtg_marmoset","split":"development","first":"m-x","second":"m-y"}
{"comparison_id":"toy-01","giver":"mtg_rhesus","split":"development","first":"r-x","second":"r-y"}
```

- **Minjun → Anshul.** Deliver the index checksum privately, aggregate exclusions, expected totals and a command for serving isolated inputs. One comparison has two pairs and four direct requests. Before biological review, six contrasts × three human receivers give **18 comparisons, 36 pairs and 72 distinct requests**. Count agent turns separately. [Rebuild twice](#reproduce-the-index) and explain differences before running.
- **Anshul → Minjun.** Keep the linkage file with the organizer. A direct worker sees one A/B/C packet. A selector sees only A/B and its allowed practice history. Lock choices before either C, then lock forecasts, failure records, traces and checksums before grading. Transfer the locks privately.
- **Minjun → team.** Verify the locks, privately compare forecasts with D and return aggregate results by condition and probe budget. Never send a hidden score back into selection. Report whether copying C explains the result and what changes with the receiver.

**Worked score for two valid outputs.** Suppose the losses against (D₁, D₂) are (0.10, 0.60) for X, (0.50, 0.20) for Y and (0.30, 0.15) for the same seeded B draw. Correct assignment averages 0.15 versus 0.55 if swapped. The assignment gain is 0.40. The two gains over B are 0.20 and −0.05. **This pair fails** because Y loses to B on D₂. Change only B’s second loss to 0.30 and the pair passes. All three gains must strictly exceed `1e-12`. Identical forecasts tie and fail.

### Pull request checklist

Open one PR per task. Start the next task on an updated base after review. Give the agent the relevant playbook prompt and review the diff yourself. Stage only the files for that task.

```bash
git status --short --branch
git diff --check
# After staging the intended code, tests and note by name
git diff --cached --check
git diff --cached --stat
git diff --cached
```

Confirm the diff contains no private paths, measured rows, donor codes, linkage, secrets, logs or predictions. Re-run your role check, the new tests and the demo. Commit on your role branch, push it with `git push -u origin HEAD` and open a PR against `main`. Paste this into the PR body.

```text
Task and reviewer
Question and expected result before running
Files changed and any effect on the frozen benchmark
Exact setup, test and demo commands from a fresh checkout
Tests passed / failed / skipped, with reasons
Expected and observed counts, units, denominators and exclusions
One failure deliberately triggered and how it was caught
Organizer-only checks completed or pending, with reproduction commands
Privacy and isolation checks
What the reviewer should reproduce in five minutes
Recommendation, remaining uncertainty and next decision
```

### Joint review and decision to scale

**Stay offline for the December work.** The [streaming validation](docs/modal-pilot.md#what-blocked-the-first-streaming-rollout) fell short of 15/15 synthetic checks. Service warmups cannot replace failed checks. Anshul must reconcile all attempts, demonstrate isolation and show that identical B forecasts never pass. Minjun must show that unused real draws beat independent B and exchanged real draws within each proposed family. Investigate failures and disclose weak directions before expanding. See [simple baselines](https://www.nature.com/articles/s41592-025-02772-6) and [biological replication](https://www.nature.com/articles/s41467-021-25960-2) for context.

| Proposed milestone | Anshul | Minjun |
|---|---|---|
| **Dec 31** | Deliver tested replay, failure analysis, model recommendation and cost estimate. | Freeze definitions, predicted difficulty, donor splits, exclusions and analysis plan. Review controls. |
| **Jan 1–7** | Quote [three fresh trials](docs/paired-batch.md#prepare-on-the-organizer-host) at 59 pairs × 2 requests × 3 trials = 354 generations per model. List checks and agent turns separately. | Reconcile the 24 animal → human, 23 human donor and 12 cross-assay pairs. Check uncertainty and direction-level coverage. |
| **Jan 8–15** | Run only approved comparisons and ablations after readiness, data and budget checks. Treat feedback as a separate experiment. | Grade locked outputs. Analyze animal → human first, then remaining tissues, cohorts and assays. Compare observed and predicted difficulty. |
| **Jan 16–19** | After method lock, collect any authorized single-query spleen outputs before viewing results. Reproduce feedback curves. | Report the three human spleen receivers individually. Explain the limits of confirmation within existing studies. |
| **Jan 20–26** | Reproduce figures, finish the environment and agent sections and check submission requirements. | Reproduce the leaderboard, assemble the anonymous draft and check claims against the tables. Document retrospective validation, AI assistance and a path to independent measurement. |

Bring Will one joint recommendation on December 31 with the proposed panel, cost ceiling and evidence for or against proceeding. Get scientific sign-off before the planned **January 27, 2027 AoE** [TACoS Track 1 deadline](https://tacos-workshop.github.io/cfp.html).

### Reporting rules to freeze before the paired run

- **Primary pass rate.** Every assigned pair counts equally. Divide passes by all pair attempts across three fresh trials. Missing or invalid generations fail the pair. The December preview has one trial. Its [new scorecard](evaluation/paired_report.py) is a post hoc analysis. Preserve the original 50/25/25 report for comparison.
- **Donor-balanced pass rate.** Average repeats within pair, then pairs within receiver donor and target contrast, contrasts within donor, donors within direction and directions within transfer family. Weight families by their share of assigned pairs. Show animal → human separately. The preview has one target contrast per direction in each family. The full core reuses inputs and needs its own replay.
- **Distributional fidelity and coverage.** Rank valid predictions by raw MMD² against measured D. Lower is better. Report the mean over valid generations and the mean over inputs valid for all models in the same trial. Count each distinct input once per model and trial for fidelity. Require at least 95% valid outputs in every contributing direction for an aggregate rank. Show valid generations and complete pairs separately. For a direction with six or eight requests in a single trial, one invalid answer is already below 95%. Mark the model unranked and still show its observed pass rate.
- **Real-cell comparison.** Separately report how often loss falls within 10% of mean real-redraw loss against the same D, plus the [direction-level statistical test](evaluation/README.md#ranking-and-statistical-decisions). Keep the donor as the unit of uncertainty. Show leave-one-donor-out ranges and treat groups with three to five receivers as descriptive. No percentage is a calibrated probability of patient benefit.

### Reproduce the index

**Any checkout.** Review the aggregate table with `python3 -m unittest discover -s tests -p 'test_paired_core.py' -v`. This checks the published counts only.

**Organizer only.** Use the [local development matrices](alpha/README.md#local-data-layout) and the environment from [setup](#start-from-a-clean-checkout). Use two fresh paths under `runs/`. If either exists, choose new names here and in the M1 command. The subshell stops on any failed build or difference.

```bash
(
  set -e
  first=runs/paired-core-review
  second=runs/paired-core-review-repeat
  test ! -e "$first"
  test ! -e "$second"
  for directory in "$first" "$second"; do
    .venv/bin/python -m tools.paired_core --output "$directory"
    diff -u alpha/metadata/paired_core.csv "$directory/coverage.csv"
  done
  for file in coverage.csv components.jsonl pairs.jsonl manifest.json; do
    cmp "$first/$file" "$second/$file"
  done
  echo "Both builds match and agree with published coverage."
)
```

The [index builder](tools/paired_core.py) makes no provider calls. Only `coverage.csv` is for publication. Keep `components.jsonl`, `pairs.jsonl`, the run manifest, measured data, keys and prediction logs on the organizer host. A worker receives one isolated input.

## Manuscript

The [TACoS manuscript](paper/iclr2027_tacos_workshop.tex) and [bibliography](paper/iclr2027_conference.bib) live in [paper/](paper/). The [sync helper](tools/sync-paper) maps this folder to the root of the Overleaf project. Sync is manual.

On a new clone, add the project's Git URL once with `git remote add overleaf <project-git-url>`. Use the URL from Overleaf's Git integration and keep credentials out of the URL. The original organizer checkout already has this remote.

| Goal | From the repository root |
|---|---|
| Compare the two copies | `./tools/sync-paper status` |
| Bring Overleaf edits to GitHub | Run `./tools/sync-paper pull`, review the merge, then push the current branch to GitHub as usual. |
| Send local manuscript edits to Overleaf | Commit the files under `paper/` separately, check status, then run `./tools/sync-paper push`. |

Start with a clean working tree. Resolve any merge conflicts before pushing. Only committed manuscript files and their Git history go to Overleaf. Keep private inputs, results and credentials out of the manuscript folder and commit messages.

## Data and prior results

[Example A/B/C input](alpha/examples/mouse-to-lemur.json) · [Attribution](alpha/README.md#sources-and-attribution) · [By source](alpha/metadata/sources.csv) · [By cell type](alpha/metadata/cell_types.csv) · [By donor](alpha/metadata/donors.csv) · [Study exclusions](docs/matched-studies.md) · [Design variables](docs/design-space.md)

[Run the original single-query evaluation](evaluation/README.md#run-on-the-measured-alpha) · [Dataset audit](cross_species/README.md) · [Modality audit](cross_modality/README.md) · [Capacity by tissue](cross_species/capacity.csv) · [Donor eligibility code](cross_species/audit.py)

On the [earlier single-query evaluation](evaluation/results/mmd/README.md), resampling receiver anchors scored 0.3406 MMD² over the 7,894 eligible animal-to-human episodes. Another eight real cells averaged 0.0658. No baseline established the 10% margin. In the [scripted feedback study](evaluation/rehearsal/V2.md), better practice scores did not reliably improve hidden predictions. Both findings motivate the paired controls.

The longer-term question for personalized medicine is whether a model can recover variation specific to the receiver. A future test would compare a locked prediction against a separately acquired measurement of that donor and type. Current data cannot establish patient outcomes or treatment effects.

<details>
<summary>Earlier feasibility screens and reproduction commands</summary>

## Which designs are feasible in the larger studies?

The following counts use study metadata before the [alpha selection and quality filters](alpha/README.md). They describe candidates for future sampling. Only the measured release is ready to feed to models.

### Choose the giver and receiver

The [five-primate core](cross_species/five_primate_core.csv) supports all 20 directed transfers between human, chimpanzee, gorilla, rhesus macaque and marmoset. Each of 33 consensus cell types has at least 16 nuclei in every one of 20 donors. That gives **163,680 templates per direction** before sampling donors or cells. Hold the receiver, hidden target and anchor identities fixed while changing only the giver species.

[Compare directions](cross_species/directions.csv) · [Cohort and counting details](cross_species/README.md#a-balanced-panel-for-all-20-primate-directions)

### A matched lung comparison in the metadata

Hold the human cells and anchor allocation fixed. Change the source from mouse to mouse lemur. The mouse lemur is a primate. This example uses matching Cell Ontology labels across all three atlases.

| Anchor or target | Required animal cells | Required human cells |
|---|---:|---:|
| Natural killer cell | 11 | 11 |
| Vein endothelial cell | 11 | 11 |
| Pulmonary alveolar type 2 cell | 10 | 10 |
| CD8-positive alpha-beta T cell | 16 | 8 generated, at least 64 in the hidden reference pool |

After excluding potentially contaminated and mixed lemur cells, the alpha has no matched three-species lung template. It keeps the three pairwise comparisons separate. In the original metadata the complete example is supported by **3 mouse donors, 4 mouse lemur donors and 3 human donors**. A tempting alternative with B cells, NK cells and monocytes as anchors for a CD4 T-cell target only has enough cells in two lemurs. It is excluded.

## How to interpret the scale

The [matched motor cortex study](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE229169) alone supports 16,380 human donor and anchor configurations that can be attempted from either macaque or marmoset. There are 45 distinct human donor–target groups and only three human donors. Use repeated configurations to probe sensitivity to the supplied context. Estimate generalization across donors and studies. A metadata match still needs checks of cell annotations, orthology and assay comparability.

## Reproduce the feasibility screen

Python 3.10+ and the standard library suffice for the checked-in aggregate data.

```bash
python3 cross_species/audit.py
python3 cross_species/directions.py
python3 cross_modality/audit.py
python3 -m unittest discover -s tests -v
```

Use the full and B+C conditions to measure the added value of A on the same cases. The alpha supports real-cell calibration and controlled donor swaps. Small reference groups can support feasibility checks while giving noisy estimates of distributional fidelity.

**Scope.** Retrospective research benchmark under development. Human data are observational and the scientific task is population-level generation. Clinical conclusions and prospective validation are outside this screen. The [earlier evidence-revision pilot](docs/evidence-pilot.md) remains separate.

</details>

## Reach Goals / Future Work

The first six tracks ask **what changes a model can generalize across**. CellAnalogy-Agent can run on top of any of them and asks a second question. **Can an AI co-scientist design a useful comparison, learn from the result and improve its prediction?**

| Track | Generalization challenge | Where it stands |
|---|---|---|
| **CellAnalogy-Species** | Mouse → human or rhesus macaque → human. Which features of a cell population transfer across species? | [Core tasks](alpha/metadata/paired_core.csv). Compare animal sources while holding the human receiver fixed. |
| **CellAnalogy-Modality** | RNA ↔ surface protein and RNA ↔ chromatin accessibility. Can relationships observed in the anchors predict a new cell state? | [Four marrow directions](#how-do-we-translate-across-modalities) in the core. |
| **CellAnalogy-Donor** | Individual → individual. Does the prediction fit the intended donor better than another person? | [Pilot control](docs/paired-batch.md#offline-checks-on-the-selected-pairs). Test specificity by [swapping receiver anchors](docs/mts-minjun.md#m2). |
| **CellAnalogy-Tissue** | Tissue → tissue. Can the model predict how the same cell type changes between organs? | Proposed. The [spleen holdout](docs/spleen.md) tests species transfer within a new tissue. Here the giver and receiver would be different organs. |
| **CellAnalogy-Disease** | Healthy → diseased populations. Can changes observed in the anchors predict the disease-associated profile of a withheld cell type? | Proposed. Requires comparable groups matched on tissue, assay and other relevant donor characteristics. |
| **CellAnalogy-Perturbation** | Untreated → treated populations. Can the model predict the response of a cell type for which it sees only untreated cells? | Proposed. Requires measured controls and treated references under the same intervention conditions across cell types. |
| **CellAnalogy-Agent** | Can an agent use feedback over multiple turns to improve predictions on hidden cells at fixed cost? | [Scripted pilot](evaluation/rehearsal/V2.md) complete. [Model comparison](docs/mts-anshul.md#a3) planned. |

New biological tracks must meet the same [eligibility rules](docs/design-space.md). At least three distinct donors in each domain must jointly support all anchors and targets after filtering.

### CellAnalogy-Agent and AI co-scientist capabilities

**Can an agent tell when a better practice score is misleading?** A rule that ignores C and returns the same typical receiver cells for every query can achieve low average error. It will always tie on the [paired assignment test](#what-does-a-passing-score-establish). An AI co-scientist should be able to spot this risk, choose a comparison that exposes it and revise its method before seeing the answer.

The [scripted pilot](evaluation/rehearsal/V2.md) illustrates the challenge. Across 738 single-query tasks, practice MMD² improved from **0.45149 to 0.41784** between the first and fourth probes. On hidden cells, the feedback policy scored **0.34738** versus **0.34697** without feedback. Lower is better. We saw no clear improvement on hidden cells.

**The next experiment** tests one part of that capability with the existing eight prediction rules.

1. **Test a method.** Using A and B only, the agent chooses a rule. The environment holds out each anchor population in turn and reports how well the rule predicts it.
2. **Revise and commit.** The agent tries four distinct rules. Record its preferred rule after 1, 2 and 4 probes. Lock all choices before either target query C appears.
3. **Measure transfer.** Apply each chosen rule to both queries separately. Compare hidden MMD² and paired pass rate against the same model choosing without feedback under the same budget. D stays private throughout.

**The longer-term goal is to test experimental judgment.** Give the agent a limited budget to propose a hypothesis, choose a control and state what result would change its decision. For example, if it claims to capture donor biology, let it request a donor swap on practice data. Does it revise that claim when the swap makes no difference? Evaluate the decision against held-out evidence and report it separately from generation quality.
