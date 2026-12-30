# CellAnalogy study decisions

**Current decision.** Prioritize [M3 feature alignment](mts-minjun.md#m3) before expanding the panel of models. Compare aligned and shuffled columns on a fixed gene set and report the copy shortcut. Withhold donor-specific generalization claims while receiver-dependent gene selection remains unresolved. Require the [Stratified B and rank sensitivity comparison](paired-robustness.md) alongside each new paired scorecard.

**Primary question** — With three cross-domain anchor populations, can a frozen model generate the distribution of a fourth population in a particular receiver? Start with animal-to-human translation by tissue and cohort. Test RNA, protein and accessibility separately. The model’s job in a discovery workflow is to propose a missing measurement. An organizer compares it with measured cells. A low error from copying B is a warning that a plausible prediction need not convey information about C.

**Secondary question** — At the same four-probe budget, does A/B feedback help an agent choose a transfer method that improves hidden D? A result in the [scripted study](../evaluation/rehearsal/V2.md) is evidence about the policy tested. A stronger general claim would need replicated gains against both feedback-blind and fixed controls, with comparable completion and improved paired assignments. No policy training or gradient updates form part of this study.

[MTS Next Steps](../CONTRIBUTING.md#mts-next-steps) covers the 10,556-pair [development core](reconstructed-tasks.md). Test whether two different queries on identical anchors produce two correctly matched populations that each improve on Resample B. The [initial pilot plan](paired-pilot.md) gives offline control results specific to its 59-pair sample.

## What has been measured

* [Release inventory](../alpha/metadata/README.md) and [split definitions](../evaluation/results/mmd/folds.csv) describe study donors, task reuse, eligibility and the two controlled lung cohorts. All current development results are retrospective. Selection of measures and controls drew on earlier development observations.
* [MMD² results and figure](../evaluation/results/mmd/README.md) report five local baselines, matched target and donor interventions, five-seed controls and the separate 10% margin calculation. The interval estimates quantify sampling across observed receiver donors conditional on the giver design. The system supplies no calibrated per-prediction confidence.
* [Spleen](spleen.md) contains previously unused study donors and an unscored tissue slice from the existing studies. Its 36 primary mouse-to-human episodes test transfer to three people. Keep each donor visible in the organizer analysis. This small sample supports descriptive confirmation only.
* [Frontier pilot](frontier-pilot.md) documents the six-model OpenAI and Anthropic comparison and approval gates. Fit only on A/B if fitting is allowed. For frozen direct generation, the host commits the A/B prefix and sends a single stateless request including C. It cannot undo pretraining. Keep the resulting tracks separate.
* The [paired preview](paired-batch.md#reading-the-scorecard) has one trial per model for Astra 6.3 and Opus 5.6. Equal-pair aggregation and the task-proportional donor analysis were chosen after viewing the pilot. Preserve the original weighting and report this change. Use separate, prospectively specified trials for replication.

## Decision points before January 27

| Target date | Deliverable or decision |
|---|---|
| Dec 24–31 | Review the measured study and verify author OpenReview profiles. Freeze MMD², eligibility, model versions, masking, output rules, feedback arms, costs and the donor exclusions before any paid evaluation. |
| Jan 1–7 | Keep the completed 101-task pilot separate. Review failures and usage from the paired preview. Three fresh trials on 59 pairs require 354 generations per model and new budget and data approval. The feedback study requires separate approval. |
| Jan 8–15 | Decide on scale from observed costs and completion. Prioritize animal-to-human transfer across tissues and cohorts, then paired assay directions. Record exact model revisions, repeated seeds and failures. Avoid tuning the scorer or reallocating budget toward easy directions. |
| Jan 16–19 | After method lock, collect all authorized confirmation outputs before inspecting any outcomes. Keep development and confirmation tables separate. Describe cohort and technical confounding, annotation compatibility and small donor counts. |
| Jan 20–26 | Human authors check claims against tables, document AI assistance, prepare an anonymous workshop PDF, inspect appendices and verify reviewer and attendance obligations. Use only results actually collected. |
| Jan 27, 2027 AoE | Submission deadline under the [TACoS call](https://tacos-workshop.github.io/cfp.html). Track 1 covers scientific agent evaluations and allows up to eight pages. Confirm the current requirements and OpenReview receipt. |

The [workshop call](https://tacos-workshop.github.io/cfp.html) permits retrospective benchmarks that explain a path to experimental validation. The present endpoint is agreement with real cells from a held-out population in existing data. The future experimental question is whether a frozen prediction would agree with an independently acquired measurement of the same donor and type. That question remains open. This study adds no outside cohort, collaboration or laboratory procedure. Donor specificity would be a prerequisite for a personalized research model, and clinical validation would require separate evidence.
