<a name="ankh-labs-mts-next-steps"></a>

# MTS Next Steps

**Research priority · [M3 feature alignment](docs/mts-minjun.md#m3).** Complete the M2 handoff, then compare aligned and shuffled giver columns on identical shared genes before expanding model runs. Minjun owns the mapping and exclusions. Anshul checks prediction order and the [paired sensitivity report](docs/paired-robustness.md). Withhold donor-specific generalization claims until the effect of receiver-selected panels is resolved.

**First pull requests due December 29, 2026. Team review December 30.** Start with the task in your row. Each playbook includes a prompt for each later task, tests, expected outputs and the evidence to send your reviewer.

| Owner | First PR | Review partner | Detailed instructions |
|---|---|---|---|
| [Anshul · MTS 1](#anshul) | [A1 · Audit scoring and replay](docs/mts-anshul.md#a1). Account for every failed pair and demonstrate one reproducible four-probe run. | Minjun checks the scoring math. | [Environment and evaluation playbook](docs/mts-anshul.md) |
| [Minjun · MTS 2](#minjun) | [M1 · Match cortex tasks and test copying](docs/mts-minjun.md#m1). Hold the human receiver fixed across both animal sources and measure the copying shortcut on the separate pilot. | Anshul checks the joins and data isolation. | [Biological validation playbook](docs/mts-minjun.md) |
| Will · Research lead | Decide which scientific claims the evidence supports and which comparisons to fund. | Both MTS bring a joint recommendation. | [Study decisions](docs/translation-study.md) |

[Setup](#start-from-a-clean-checkout) · [Alpha-003 download](#alpha-003-organizer-access) · [Anshul’s agent prompt](#anshul) · [Minjun’s agent prompt](#minjun) · [Handoff and meeting](#first-joint-check) · [PR checklist](#pull-request-checklist) · [January plan](#joint-review-and-decision-to-scale) · [Reporting rules](#reporting-rules-to-freeze-before-the-paired-run) · [Reproduce the index](#reproduce-the-index)

## Start your task

New checkout? Follow [setup](#start-from-a-clean-checkout) first. From the repository root, run your checks and paste the second command’s output into your coding agent. Use synthetic examples and checked-in metadata. Keep measured cells, private logs and credentials out of Git and agent sessions.

### Anshul · Environment and evaluation

Start on `mts/anshul-replay`. [A1 instructions](#anshul) · [Full tutorial](docs/mts-anshul.md#a1)

```bash
python3 -m tools.mts_start anshul
python3 -m tools.mts_start anshul --prompt A1
```

Next up · [A2 · Inference reliability](docs/mts-anshul.md#a2) · [A3 · Feedback experiment](docs/mts-anshul.md#a3) · [A4 · Optional prediction function proposal](docs/mts-anshul.md#a4)

### Minjun · Biological validation

[M1 is merged](https://github.com/willibmwang/cellanalogy/pull/1). Review it on current `main` with [the M1 handoff checks](#first-joint-check) and [Minjun’s playbook](docs/mts-minjun.md#m1).

```bash
python3 -m tools.mts_start minjun
python3 -m tools.mts_start minjun --prompt M1
```

Next up · [M2 · Donor specificity](docs/mts-minjun.md#m2) · [M3 · Feature alignment](docs/mts-minjun.md#m3) · [M4 · Generalization and statistics](docs/mts-minjun.md#m4)

## What the pilot taught us

The [paired preview](docs/paired-batch.md) asks whether models can predict the correct cell populations. The next experiments must also distinguish failure to deliver a prediction from failure to transfer biology.

| Finding from the December pilot | Consequence for the next experiment |
|---|---|
| Six of eight zero-scoring models returned no complete pairs. Across all 17 Modal models, 200 of 1,003 assigned pairs had two valid matrices. Of those, 169 matched the correct targets and 56 also beat Resample B on both. | **Anshul** reports request completion, pair validity, target matching and joint pass separately. Keep all assigned pairs in the headline denominator. |
| Taking the first eight C rows passed 19 of 23 human donor pairs. In 11 of GPT-OSS’s 13 passes, both forecasts equaled those first eight rows exactly. | **Minjun** runs copy controls and tests whether changing only the receiver changes which prediction fits best. Exact equality identifies a shortcut without establishing intent. |
| The human donor control uses the same 64 columns on both sides. The animal → human pairs shared a median of just 14 names after case folding. | **Minjun** separates feature alignment from biological transfer. Name overlap alone cannot establish orthology. |
| A model can choose a better practice rule on A/B and still produce worse predictions against D. | **Anshul** compares feedback with blind selection at equal cost and records the chosen rule before observing either C. |

## Start from a clean checkout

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
| Minjun | Use current `main` for the M1 review | `python3 -m tools.mts_start minjun --prompt M1` |

Paste the output into a new agent session. Ask it to show a diff and test results. Review those before moving on. For later tasks, substitute `A2`, `A3`, `A4` or `M2`, `M3`, `M4`. A4 is an optional proposal.

- **Check your output.** Both roles should see 10,556 pairs, 21,112 slots and 15,804 distinct requests. Anshul has 19 basic tests and 81 with `--full`. Minjun has 28 and 68 respectively. Both full runs include a synthetic check of the handoff from matcher to grader. Anshul’s full check replays a tiny two-column A/B example twice and prints choices at 1, 2 and 4 probes. The measured output width stays 64. Minjun should see 24 marmoset and 33 rhesus cortex pairs before matching.
- **Separate the coding agent from the evaluated model.** Give a coding agent the checkout, a prompt below and synthetic examples. Keep credentials, private inputs, cell rows, linkage files, predictions and logs out of its context and out of Git. Use the [organizer workflow](#reproduce-the-index) for measured data. Return reviewed aggregates only.
- **If you lack the private files**, ship the code, synthetic tests, expected counts and one organizer command. Label measured checks `pending`. The public CSV cannot prove a row-level match. A skipped test is not a pass.
- **Scope for both first PRs.** Work offline on development tasks. Preserve the original runs, packet order, scorer and [spleen confirmation split](docs/spleen.md). No API submissions, cloud deployments, new cohorts or model training. Existing commands are labeled in the playbooks. Proposed commands become acceptance tests for the code you write.

## Anshul

**Own the environment, inference reliability and scorer.** [Open the full tutorial](docs/mts-anshul.md). Paste this block into your agent from the checkout. Start with A1.

```text
Work in CellAnalogy as Anshul, MTS 1. Read CONTRIBUTING.md through
"Reporting rules", then docs/mts-anshul.md section A1.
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

## Minjun

**Own biological validity, controls, private grading and statistics.** [Review the merged M1 results](docs/mts-minjun-cortex-review.md) and prepare the joint demo with Anshul. Run `python3 -m tools.mts_start minjun --prompt M1` for the review prompt. Start follow-up work from an updated `main` on a new branch.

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

<a name="review-and-handoff"></a>

## First joint check

**December 29** · M1 has merged. Open A1 separately and cross-review the two implementations. Both demos must work on synthetic inputs from a fresh checkout. Include an organizer checklist for anything that depends on private data.

**December 30** · Bring one example all the way from matching to a verdict. Use this agenda even if the organizer checks are pending.

1. **Minjun demonstrates the join (5 min).** Start with three invented human receivers and three donors per animal species. For one receiver, show the two lines below. Both lines share ordered human B, the same 64 receiver features and the same D₁ and D₂ sets. Only the animal side changes. Now change one B row in one species. Show why that match is lost and why the two remaining receivers cannot support this template.
2. **Anshul demonstrates replay (5 min).** Run the [A1 demo](docs/mts-anshul.md#a1) with seed 11. Show one selection at each of 1, 2 and 4 probes. Change C and D, rerun and verify identical decisions before commitment. Alter one logged action and show that replay rejects it. Finally, remove one answer and verify the pair remains in the denominator.
3. **Cross-check one score (5 min).** Minjun computes the example below before Anshul reveals the scorer’s verdict. Anshul independently checks Minjun’s donor intersections and that no mapping reaches a worker. Run the other person’s synthetic test and leave the command and result in the review.
4. **Bring Will a decision (5 min).** Give the proposed comparison, what the controls let us claim, one unresolved risk, the next experiment and its cost. Mark each check passed, failed or pending. Keep uncertain directions visible.

**Private handoff for M1 and A3.** Minjun’s `comparison.jsonl` has two rows per matched comparison. These illustrative strings stand in for full `request_sha256` values from `components.jsonl`. Keep the `first` and `second` order from `pairs.jsonl` for targets X and Y.

```jsonl
{"comparison_id":"toy-01","giver":"mtg_marmoset","split":"development","first":"m-x","second":"m-y"}
{"comparison_id":"toy-01","giver":"mtg_rhesus","split":"development","first":"r-x","second":"r-y"}
```

**Check the handoff offline.** Run `.venv/bin/python -m unittest discover -s tests -p 'test_mts_handoff.py' -v` on the synthetic fixture. On the organizer host with [verified alpha-003](#alpha-003-organizer-access), run `bash tools/mts_minjun_verify.sh`. Both builds must agree. The [handoff check](tools/mts_handoff.py) runs the existing scripted selector, reconstructs each direct request, then grades identical B forecasts. Expect 72 valid outputs and zero solved pairs. It makes no model calls. A `REVIEW` result returns a nonzero exit code. Inspect the aggregate reports before proceeding, including when new donor aliases change the roster.

- **Minjun → Anshul.** Deliver the index checksum privately, aggregate exclusions, expected totals and a command for serving isolated inputs. One comparison has two pairs and four direct requests. Before biological review, six contrasts × three human receivers give **18 comparisons, 36 pairs and 72 distinct requests**. Count agent turns separately. [Rebuild twice](#reproduce-the-index) and explain differences before running.
- **Anshul → Minjun.** Keep the linkage file with the organizer. A direct worker sees one A/B/C packet. A selector sees only A/B and its allowed practice history. Lock choices before either C, then lock forecasts, failure records, traces and checksums before grading. Transfer the locks privately.
- **Minjun → team.** Verify the locks, privately compare forecasts with D and return aggregate results by condition and probe budget. Never send a hidden score back into selection. Report whether copying C explains the result and what changes with the receiver.

**Worked score for two valid outputs.** Suppose the losses against (D₁, D₂) are (0.10, 0.60) for X, (0.50, 0.20) for Y and (0.30, 0.15) for the same seeded B draw. Correct assignment averages 0.15 versus 0.55 if swapped. The assignment gain is 0.40. The two gains over B are 0.20 and −0.05. **This pair fails** because Y loses to B on D₂. Change only B’s second loss to 0.30 and the pair passes. All three gains must strictly exceed `1e-12`. Identical forecasts tie and fail.

## Pull request checklist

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

## Joint review and decision to scale

**Stay offline for the December work.** The [streaming validation](docs/modal-pilot.md#what-blocked-the-first-streaming-rollout) fell short of 15/15 synthetic checks. Service warmups cannot replace failed checks. Anshul must reconcile all attempts, demonstrate isolation and show that identical B forecasts never pass. Minjun must show that unused real draws beat independent B and exchanged real draws within each proposed family. Investigate failures and disclose weak directions before expanding. See [simple baselines](https://www.nature.com/articles/s41592-025-02772-6) and [biological replication](https://www.nature.com/articles/s41467-021-25960-2) for context.

| Proposed milestone | Anshul | Minjun |
|---|---|---|
| **Dec 31** | Deliver tested replay, failure analysis, model recommendation and cost estimate. | Freeze definitions, predicted difficulty, donor splits, exclusions and analysis plan. Review controls. |
| **Jan 1–7** | Quote [three fresh trials](docs/paired-batch.md#prepare-on-the-organizer-host) at 59 pairs × 2 requests × 3 trials = 354 generations per model. List checks and agent turns separately. | Reconcile the 24 animal → human, 23 human donor and 12 cross-assay pairs. Check uncertainty and direction-level coverage. |
| **Jan 8–15** | Run only approved comparisons and ablations after readiness, data and budget checks. Treat feedback as a separate experiment. | Grade locked outputs. Analyze animal → human first, then remaining tissues, cohorts and assays. Compare observed and predicted difficulty. |
| **Jan 16–19** | After method lock, collect any authorized single-query spleen outputs before viewing results. Reproduce feedback curves. | Report the three human spleen receivers individually. Explain the limits of confirmation within existing studies. |
| **Jan 20–26** | Reproduce figures, finish the environment and agent sections and check submission requirements. | Reproduce the leaderboard, assemble the anonymous draft and check claims against the tables. Document retrospective validation, AI assistance and a path to independent measurement. |

Bring Will one joint recommendation on December 31 with the proposed panel, cost ceiling and evidence for or against proceeding. Get scientific sign-off before the planned **January 27, 2027 AoE** [TACoS Track 1 deadline](https://tacos-workshop.github.io/cfp.html).

## Reporting rules to freeze before the paired run

- **Mandatory comparisons.** Keep the frozen grader and historical scorecards. For every paired preview report, include Stratified B overall and by arm. Show each model's margin over that shortcut under the original rule and the mean of 100 B reference losses. Report changed verdicts, ties and rank reversals. With fewer than two eligible models, mark ranking stability unavailable. Use the same validity floor under both rules.
- **Scope of claims.** Report target discrimination and joint pass separately. A positive average receiver advantage can reflect which donor chose the genes. Withhold donor-specific claims until the panel and target-exchange checks are resolved and independently reviewed.
- **Primary pass rate.** Every assigned pair counts equally. Divide passes by all pair attempts across three fresh trials. Missing or invalid generations fail the pair. The December preview has one trial. Its [new scorecard](evaluation/paired_report.py) is a post hoc analysis. Preserve the original 50/25/25 report for comparison.
- **Donor-balanced pass rate.** Average repeats within pair, then pairs within receiver donor and target contrast, contrasts within donor, donors within direction and directions within transfer family. Weight families by their share of assigned pairs. Show animal → human separately. The preview has one target contrast per direction in each family. The full core reuses inputs and needs its own replay.
- **Distributional fidelity and coverage.** Rank valid predictions by raw MMD² against measured D. Lower is better. Report the mean over valid generations and the mean over inputs valid for all models in the same trial. Count each distinct input once per model and trial for fidelity. Require at least 95% valid outputs in every contributing direction for an aggregate rank. Show valid generations and complete pairs separately. For a direction with six or eight requests in a single trial, one invalid answer is already below 95%. Mark the model unranked and still show its observed pass rate.
- **Real-cell comparison.** Separately report how often loss falls within 10% of mean real-redraw loss against the same D, plus the [direction-level statistical test](evaluation/README.md#ranking-and-statistical-decisions). Keep the donor as the unit of uncertainty. Show leave-one-donor-out ranges and treat groups with three to five receivers as descriptive. No percentage is a calibrated probability of patient benefit.

## Alpha-003 organizer access

**Minjun and Anshul** can use the same development ZIP for measured checks. The public clone includes metadata only. Run these steps yourself on a trusted machine, outside any agent or model session.

1. Sign in to GitHub with your account that has write access to this repository. Open [Releases](https://github.com/willibmwang/cellanalogy/releases) and find the **alpha-003 · organizer data** draft. Download `cellanalogy-alpha-003.zip` (280 MiB). Keep it zipped and outside the checkout. A 404 usually means you need to switch accounts or check your repository permissions. **Never publish the draft.** It contains the hidden answers.
2. From the repository root on current `main`, run the two commands below with Python 3.11–3.13. Substitute your download path if needed. Skip the first command if you already have a combined folder. The installer refuses to overwrite it.

```bash
python3 -m tools.install_alpha "$HOME/Downloads/cellanalogy-alpha-003.zip"
python3 -m tools.install_alpha --check
```

The installer checks the [pinned manifest](alpha/releases/alpha-003.json) and SHA-256 hashes before installing exactly `cellanalogy_alpha.h5ad`, `episodes.jsonl` and `manifest.json` under **`../datasets/combined/`**, beside the clone. If verification fails, keep the existing data intact and check the download in a separate workspace. The ZIP excludes the sealed confirmation set, staging tables, model stream and run logs. Use `--check` for this bundle. The full source audit in `alpha.check` requires staging files.

- **Minjun** · Install the [scientific dependencies](#start-from-a-clean-checkout), then [rebuild the paired index](#reproduce-the-index) before running the [M1 matcher](docs/mts-minjun.md#m1). Use `pairs.jsonl` and `components.jsonl` from the rebuild. The raw episodes alone do not contain the reconstructed pairings.
- **Anshul** · [A1](docs/mts-anshul.md#a1) runs on synthetic inputs. Keep the ZIP and installed directory inaccessible to workers during organizer checks. A worker receives only its allowed input.

## Reproduce the index

**Any checkout.** Review the aggregate table with `python3 -m unittest discover -s tests -p 'test_paired_core.py' -v`. This checks the published counts only.

**Organizer only.** Use the [verified development files](#alpha-003-organizer-access) and the environment from [setup](#start-from-a-clean-checkout). Use two fresh paths under `runs/`. If either exists, choose new names here and in the M1 command. The subshell stops on any failed build or difference.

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
