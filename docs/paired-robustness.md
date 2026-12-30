# How sensitive is the paired preview?

The native and Modal scoring commands now require Stratified B and a comparison of the original and mean-of-100 pass rates. They save a separate `robustness-v2.json` beside each new scorecard. This file includes a digest of the scorecard. A conflicting report blocks replacement. The [frozen grader](../evaluation/paired_score.py), validity floor, historical scorecard format and model inputs stay unchanged.

The standalone replay commands below leave stages untouched and make no provider calls. Keep the [M3 alignment investigation](mts-minjun.md#m3) separate from the preview. Withhold donor-specific generalization claims while panel selection remains a confound.

## Reproduce the synthetic example

Use the [scientific environment](../CONTRIBUTING.md#start-from-a-clean-checkout) from the repository root.

```sh
.venv/bin/python -m tools.paired_robustness --synthetic
.venv/bin/python -m tools.paired_robustness --synthetic --json
.venv/bin/python -m unittest discover -s tests -p 'test_*robustness*.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_shortcut_controls.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_receiver_sensitivity.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_rank_stability.py' -v
```

One invented pair illustrates the distinction. The borderline forecast matches the right targets but misses the original B threshold. It passes against the expected B loss. The perfect forecast always wins or ties for first. The missing forecast still has one assigned attempt and no rank. Giving both queries the same B sample produces a tie every time. The panel example reverses sign when the selecting donor changes and has zero advantage under the third donor's panel. These are constructed checks, with no measured results.

## Organizer replay

Use the [verified alpha-003 development bundle](../CONTRIBUTING.md#alpha-003-organizer-access) on the organizer host. Run the controls alone before spending money. To compare existing forecasts, supply the path to one locked native pilot, a **complete** native three-trial series root, or one locked Modal pilot. Keep native and Modal results separate.

```sh
.venv/bin/python -m tools.paired_robustness --controls-only --json
.venv/bin/python -m tools.paired_robustness --stage sealed/alpha003-paired-preview --json
```

The [loader](../evaluation/gateway/robustness.py) checks every prediction lock, plan and message before opening the reader. It reconstructs the preview, checks the serialized requests and regrades in memory. It ignores previously written scores. Only aggregate results are printed. Record the code revision and seed lists with the report. Keep the organizer files private.

## Understand the scores

Every model has 59 assigned pair attempts per trial. Every repeated control has 100 attempts per pair. Each attempt has equal weight here, including failures. Read these alongside the [donor-balanced results](paired-batch.md#reading-the-scorecard). The copy-C comparison covers only the human arm.

| Field | Meaning |
|---|---|
| Assignment | Among complete pairs, a correct match earns one, a tie earns half. Strict matches and ties are also counted separately. Only strict matches can pass. |
| Both beat original B | Both forecasts beat the same frozen Resample B draw on their respective targets, independent of whether the assignment is correct. |
| Matched but lost to B | Correct strict assignment with at least one forecast failing to beat B. This explains how assignment can be high when joint pass is low. |
| Original / Mean100 / Exact | Joint pass rate against the frozen draw, the mean loss across 100 new draws, or the expected loss over all uniform eight-row subsets of B. All three gains must exceed 10⁻¹². |
| Flip % | Changed verdicts divided by 100 times the number of assigned attempts. Both directions, the number of attempts ever flipped and the range of pass rates across seeds appear in JSON. |
| Net pp | Exact pass rate minus the exact pass rate with the forecasts exchanged. An exchangeable query-blind pair has zero expected net advantage, even when it sometimes passes. A finite sample can be negative. |
| Diagnostic rank | Order by joint pass rate across models meeting the frozen 95% validity floor in every arm and direction. Ties share the best occupied rank. The range uses the same 100 reference seeds for every model. |

The `rank_stability` section compares eligible models under the original and mean-of-100 thresholds. A negative rank change means a model moved up. It separates strict order reversals from new ties, broken ties and persistent ties. Kendall’s tau-b accounts for ties and is undefined for a flat ordering. With fewer than two eligible models, report insufficient coverage for rank stability. All models still receive pass rates, changes in verdicts and margins over Stratified B. Never interpret zero reversals across zero model pairs as evidence of stability.

For each pair, both targets share a reference draw. Keep predictions fixed across the entire sweep. The 100 reference seeds follow the official seed. The next 100 drive the stratified and Poisson controls. The spare-cell, independent B and copy-C controls reuse the frozen control sampler. Passing against the **mean loss** is a single decision. Averaging the **100 binary verdicts** gives a different quantity, reported as `sensitivity.mean_pass_pct`.

### Why the exact threshold is seed independent

For visible B with n rows, target D with m rows and a uniform m-row subset S of B without replacement, the expected empirical squared MMD is

```text
E[MMD²(S,D)] = 1/m + (m−1)/m × mean_off_diagonal K(B,B)
             + mean K(D,D) − 2 × mean K(B,D).
```

The frozen multiscale kernel has diagonal one. Every ordered pair of distinct B row indices occurs with equal probability. This calculation covers all 10,518,300 subsets for n = 32 and m = 8, including duplicated profiles at different indices. It removes reference-draw randomness only. The measured D sample, panel, forecasts and choice of comparator can still change the result.

### Check shortcuts before interpreting ranks

- **Stratified B** draws 3/3/2 rows without replacement from the 11/11/10 receiver blocks. Independent streams ignore A and C. Reusing one draw on both queries must always tie. Inspect each model's gain over the independent stratified control in percentage points.
- **Anchor sensitivity** swaps only the two 11-row A blocks for Poisson ABC. B, queries and random stream stay fixed. Count exact exchanges of distinct forecast matrices. A near-complementary assignment score can then be explained by swapping the predictions themselves.
- **Control separation** compares unused real draws with exchanged real draws, independent B, stratified B and, on the aligned human arm, copy-C. A tie or loss flags that arm and rule for review. This is a descriptive check, without a significance test.
- Inspect each arm and any changes in model order. Report sensitivity with the frozen pass rate. A high exact pass rate can still come from a shortcut. Before adopting a new primary rule, freeze it and confirm the comparison on separate data. Repeated seeds add no donors.

## Receiver advantage requires new panel rotations

The original 59 pairs cannot identify a panel selection effect by rescoring existing predictions. Use the [M2 design](mts-minjun.md#m2) to obtain new locked forecasts for every changed input. The [receiver audit](../evaluation/receiver_sensitivity.py) accepts verified joins in memory. Its synthetic example shows the call pattern.

1. Predeclare one `Comparison` per fixed split, giver, A, ordered C queries, ordered receiver contrast, configuration and repeat. Verify canonical donor identities and prediction locks upstream. Use one method and stratum per call to `summarize(cases)`.
2. Include three `PanelRun` entries. In turn, the intended, alternate and a distinct third donor select the ordered features from visible B alone. Within each run, hold the panel fixed for both forecasts and both references. Use separate predictions for every changed packet. Never choose a panel using D.
3. Supply the intended receiver's B, both D references and matched and alternate forecasts as ordered X/Y pairs. Bind each `LockedPair` to its comparison key, selecting donor, receiver, feature IDs and target order. Keep missing cases in the roster, with absent runs or `None` forecasts.
4. Read Δ as alternate loss minus matched loss against the same D and intended B bandwidth. Positive favors the matched receiver. Repeat after exchanging X and Y in both sets of forecasts. Half the sum of the two deltas is invariant to target exchange. Half the difference changes sign. Neither component identifies a donor mechanism.

The report compares the same complete cases across all panel sources, averages within each intended receiver, then weights receivers and panel roles equally. Inspect missingness, the third-donor estimate, panel-specific signs and the target-exchanged result alongside the average. A sign reversal can disappear in the average. Donor specificity remains unestablished by this audit alone.
