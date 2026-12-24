# A/B rehearsal experiments

See the [four-probe MMD² study](V2.md) for the current protocol, matched feedback controls and results.

## Historical energy pilot

**Recommendation. Keep four practice rounds as a development experiment.** The current feedback is too weak to justify a multi-turn leaderboard. The best A/B rehearsal score keeps improving while performance on the hidden query can get worse. A model can also score well by ignoring the requested cell type. Keep the existing [one-request and fit-then-predict tracks](../README.md) as controls.

[Results by seed](results/curve.csv) · [By transfer direction](results/directions.csv) · [Paired target check](results/paired.csv) · [Interactive environment](environment.py)

## What a turn does

1. **Reset.** A new episode contains three corresponding anchor populations, with 11/11/10 rows on each side. The controller supplies the domains, feature names, A, B, remaining budget and observable history. C, D, cell-type names, donor codes and episode IDs stay private.
2. **Choose a trial.** The agent may submit a choice such as `{"probe":"marginal/nearest"}`. The host temporarily holds out one anchor type, fits on the other two and uses the held-out giver type to predict its receiver counterpart. Repeat for all three rotations. The host fits the estimator itself. Agents cannot submit memorized B rows as trial answers.
3. **Observe and revise.** The response contains three population losses, their mean and a feature detection error. Each fold averages three seeded draws of eight cells. A lower loss is better. The logged observation changes the next decision. A repeated probe, a request for a future observation or a probe beyond the budget fails validation.
4. **Commit.** The agent can stop early with `{"commit":"marginal/nearest"}`. It must choose a tried rule. The host records the final choice and history digest. This ends interaction. The example policy uses the current winner's scope first in the next family. A new best choice can change the order of trials.
5. **Predict and verify privately.** The committed routine uses all three A/B blocks and receives C as a single query. The organizer scores predictions against D. The selecting agent never sees the real query or any D-derived feedback during search. A model generating D itself belongs in the separate direct-generation track. The organizer can replay earlier commitments offline for development analysis.

All three anchor types are visible to the agent. The 64-feature panels were selected using the entire support set. These rotations are practice on a visible panel. They are not independent tests. There is no extra cell allowance. Avoid putting D feedback into the conversation, even as a scalar or rank, since repeated attempts could reconstruct a target.

## What we tested

The scripted policy tries four count models, each with two scopes. One scope pools receiver anchors and ignores C. The other uses the B block corresponding to the A centroid closest to C in log-transformed mean counts. The four families sample each feature independently, use whole B rows as Poisson rates, shrink those rates halfway toward the mean, or use only the mean rate. All algorithms work within each side's own feature space. They have deliberately limited capacity.

For each direction, we took the first eight whole templates by stable hash or all if fewer were available. Every template retains at least three supporting donors on each side. The 738 development episodes span 24 directions, 59 receiver donors and 377 source–donor–target groups. We repeated the same episodes with three seeds. Five final draws per rule estimate mean hidden energy loss. The policy cannot select among those draws.

| Trials allowed | A/B practice gain | Hidden D gain | Improved on D | Regressed on D |
|---:|---:|---:|---:|---:|
| 1 | 0 | 0 | 0% | 0% |
| 2 | +0.0237 | −0.0048 | 11.4% | 20.8% |
| 4 | +0.0412 | +0.0144 | 43.5% | 34.4% |
| 8 | +0.0412 | +0.0144 | 43.4% | 34.5% |

Both gains are dimensionless. For loss L at the first and current trials, gain equals `(L_first − L_current) / (L_first + L_current + 1e-12)`. Positive means better. Improvements and regressions compare each choice to the first using a 10⁻¹² tie tolerance. Unchanged cases make up the remainder. Average episodes within receiver donor and target, then targets within donors, donors within direction, directions equally, and finally seeds. These are descriptive comparisons on overlapping data.

**The extra turns mostly ran out of useful choices.** Across 2,214 episode and seed combinations, the choice changed only five times between rounds four and eight. At eight rounds 1,453 choices (65.6% unweighted) ignored C at inference. The average gain against a shortcut that copied eight B rows was −0.0029. Copying is a diagnostic baseline and is outside the selectable menu.

**Controls.** With scores hidden the scripted policy uses its original rule after spending the same eight probes. We ran that control at the first seed and checked the selected predictions' losses against the first rule. The same behavior follows deterministically at the other seeds. We also computed the expected loss of a uniform random selection from the same menu. Beating a random choice can get easier when weak options enter the menu. The fixed rule and the resampling shortcut are the more informative comparisons.

**Does the chosen rule use the query?** In a secondary audit we sampled one eligible two-target family per direction and retained all donor rotations. For each of 70 pairs in 22 directions we fixed the support and the decision, changed C, and scored correct vs exchanged references. Both possible targets and the three anchors required joint support from at least three donors per side. The unrestricted rehearsal policy scored 54.2%. Restricting its choice to rules that consult C scored 58.1%. A fixed nearest-block rule scored 58.3%. The query-blind control always tied at 50%. Ties receive half credit. No uncertainty or superiority claim follows from this small post-hoc audit.

## What would qualify as hillclimbable?

[RL Environments for Dummies](https://sunny-bull-6f6.notion.site/RL-Environments-for-Dummies-3b657d469b598067b3dedea2101e72cc) is a reading guide. It asks where the task comes from, how to test the verifier and whether rewards can support improvement. The following acceptance criteria are our proposed application to OmniGenoBench.

* **Useful actions.** A model should be able to diagnose an error and change a substantive choice. [InterCode](https://arxiv.org/abs/2306.14898) illustrates the role of execution feedback. The next agent interface should allow composing a transfer rule, comparing residuals and revising the rule within a fixed compute budget. The current eight-item menu can be exhausted. It tests the feedback mechanism, not open-ended scientific problem solving.
* **Reliable verification.** Keep measured populations as the external check. Borrow independent grading, replay, null solutions and shortcut probes from [Terminal-Bench 3](https://www.frontierbench.ai/announcement) and its [review automation](https://github.com/scaleapi/terminal-bench-3-public/blob/main/TASK_REVIEW_AUTOMATION.md). Test zeros, repeated means, B copying, C-independent predictions and incorrect donor matches. Use blinded human review for disputed biological mappings. Numeric outcomes do not need a language-model judge. The local implementation separates collection from grading logically. Use trusted adapters only, since the current runner provides no operating-system sandbox.
* **Evidence of improvement.** Require better hidden fidelity and better target matching than equally budgeted fixed and feedback-blind strategies, while preserving donor specificity. Compare the same tasks with and without useful feedback. Require transfer to fresh donors after freezing the policy, measure regressions and cost, and check that effects persist across seeds. Always retain the single-request baseline.
* **Learning signal.** As in [DeepSeekMath §4.1.2](https://arxiv.org/pdf/2402.03300#page=14), relative rewards need variation among attempts on the same question. A model that always receives 0.3 on an item has no ranking signal there. A model succeeding on three of ten trials may have one. Check that variation exceeds cell-sampling and decoding noise. Run several independent trajectories per task on multiple models, with matched costs, before freezing a difficulty mix. Report a continuous score and a pass rate only if a success criterion was fixed beforehand.
* **Honest scope.** A good revision curve and learning from reinforcement training are separate results. [SCoRe](https://arxiv.org/abs/2409.12917) studies actual learning of self-correction. Our study uses scripted selection with no model training. Any policy training experiment needs its own disjoint development data and a pre/post comparison on untouched donors. Keep that separate from the frozen and A/B-only tracks. The current alpha has no sealed donor cohort.

## Reproduce

Use the same local combined dataset and dependencies as [the main runner](../README.md). Choose fresh paths for new runs. No model service is needed.

```bash
python -m evaluation.rehearsal collect runs/rehearsal
python -m evaluation.rehearsal score runs/rehearsal
python -m evaluation.rehearsal collect runs/rehearsal-blind --no-feedback
python -m evaluation.rehearsal score runs/rehearsal-blind
for seed in 20311224 20361224; do
  python -m evaluation.rehearsal collect runs/rehearsal-$seed --seed $seed
  python -m evaluation.rehearsal score runs/rehearsal-$seed
done
python -m evaluation.rehearsal.target_audit runs/rehearsal-paired
python -m evaluation.rehearsal.report runs/rehearsal runs/rehearsal-20311224 runs/rehearsal-20361224 \
  --blind runs/rehearsal-blind --paired runs/rehearsal-paired --output runs/rehearsal-report
```

For a reviewed external decision provider, use `collect` with `--budget 4 --per-direction 1 --adapter /absolute/path/to/adapter`. Put the adapter last. The controller appends `--phase decide`. Each invocation reads a JSON observation on stdin and writes one JSON action to stdout. Recreate the session from the current episode's history and prohibit persistent state. The grader uses the provider's actual choice. Invalid or incomplete runs are flagged and excluded from publication as a whole. Raw choices, per-case scores and private references stay on the organizer host.
