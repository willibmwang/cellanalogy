<a name="ankh-labs-mts-next-steps"></a>

# MTS Next Steps

**First pull requests due December 29, 2026 · Team review December 30**

[Full instructions](README.md#ankh-labs-mts-next-steps) · [Setup](README.md#start-from-a-clean-checkout) · [PR checklist](README.md#pull-request-checklist) · [Meeting agenda](README.md#first-joint-check) · [January plan](README.md#joint-review-and-decision-to-scale)

| Owner | First pull request | Reviewer |
|---|---|---|
| **Anshul · MTS 1** | [A1 · Audit scoring and replay](docs/mts-anshul.md#a1). Account for every failed pair and demonstrate one reproducible four-probe run. | Minjun checks the scoring math. |
| **Minjun · MTS 2** | [M1 · Match cortex tasks and test copying](docs/mts-minjun.md#m1). Hold the human receiver fixed across both animal sources and measure the copying shortcut on the separate pilot. | Anshul checks the joins and data isolation. |

## Start your task

From the repository root, run your checks and paste the second command’s output into your coding agent. Use synthetic examples and checked-in metadata. Keep measured cells, private logs and credentials out of Git and agent sessions.

### Anshul · Environment and evaluation

Start on `mts/anshul-replay`. [Open the A1 tutorial](docs/mts-anshul.md#a1).

```bash
python3 -m tools.mts_start anshul
python3 -m tools.mts_start anshul --prompt A1
```

Next up · [A2 · Inference reliability](docs/mts-anshul.md#a2) · [A3 · Feedback experiment](docs/mts-anshul.md#a3) · [A4 · Optional prediction function proposal](docs/mts-anshul.md#a4)

### Minjun · Biological validation

Start on `mts/minjun-cortex`. [Open the M1 tutorial](docs/mts-minjun.md#m1).

```bash
python3 -m tools.mts_start minjun
python3 -m tools.mts_start minjun --prompt M1
```

Next up · [M2 · Donor specificity](docs/mts-minjun.md#m2) · [M3 · Feature alignment](docs/mts-minjun.md#m3) · [M4 · Generalization and statistics](docs/mts-minjun.md#m4)

## Review and handoff

1. Open one PR per task against `main`. Include the [PR checklist](README.md#pull-request-checklist), test results, a failure you deliberately triggered and any organizer checks still pending.
2. Run each other’s synthetic demo from a clean checkout. Leave the command and result in the review.
3. At the [December 30 meeting](README.md#first-joint-check), walk Will through one matched comparison and one scoring decision. Bring a joint recommendation on scope, evidence and cost.
