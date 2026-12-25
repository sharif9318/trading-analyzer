# Agreement plus recovery, experiment 2

## Protocol fixed on 2026-12-25 before fitting the specialist

**Question.** Does training the [original recovery model](recovery.md) exclusively on earlier RF2 rejects help distinguish missed 1.5R targets? January–November 2026 has already been inspected. This is a retrospective comparison. No thresholds will be changed after evaluation.

### Reconstruct past rejections

The 2023–24 archive has 304 eligible EMA setups and no contemporaneous RF2 flags. Reserve January–September 2023 for warm-up. Starting October 2023, score each calendar quarter through December 2024 using a new RF2 fit on expanding history ending before the previous quarter. Calibrate its upper-third cutoff on that previous quarter alone, including ties as passes. Freeze that fitted forest and cutoff for the entire scored quarter. Keep the original two features, tree parameters, random seed and decision timing. These are simulated decisions by shorter-history models. They cannot recover the exact decisions of a live EA.

Purge any row whose full 20-bar horizon or label availability reaches the next partition. Do not use a scored quarter's outcomes to construct its gate. Store each score, cutoff and decision, including passes. Use only unambiguous rejections with completed outcomes to fit the specialist. A 1.5R target is positive. Stops and timeouts are negatives. The evaluation year and previous year's calibration outcomes cannot affect the specialist fit.

### Isolate the training change

- For 2026, use reconstructed rejections from 2023 Q4 through 2024 Q4. For a separate 2025 diagnostic, use 2023 Q4 alone. If it lacks both classes, report that diagnostic as unavailable. Keep the earlier comparison descriptive given its small training set.
- As in experiment 1, use the directional H1 EMA slope, relative M15 tick activity, directional candle body and six-bar range at the last completed bar. Fit a training-only standardizer and L2 logistic regression with C = 0.1. Do not include either forest score as a predictor.
- Use experiment 1's annual RF2 calibration groups, checked by identity hash. Lock the recovery cutoff at the lowest score of the top 10% of the prior year's calibration rejects, rounded up with ties. The 2025 calibration group for 2026 differs from the 2025 evaluation group. Never recalibrate on the scored year. Score all candidates and add only archived RF2 rejects at or above the locked cutoff. Retain every Agreement entry exactly once.
- Use the archived 2025 candle cases with ambiguity bounds. Require all 153 checked 2026 summaries and the original target assignments. Compare Agreement, standalone additions, their union, Expanded and the first recovery model. Use the same cost assumptions and decision criteria as experiment 1.

### Two separate tests

1. **Ranking.** Among the 107 archived RF2 rejects, report the probability that a randomly chosen winner outranks a nonwinner (ROC AUC, ties worth half). Compare average precision with the observed winner rate. Use 10,000 whole-month resamples with replacement, seed 20261225, to estimate percentile ranges for AUC, average precision and its excess over prevalence. Count undefined draws. Treat an AUC interval spanning 0.50 as inconclusive. Report the 2025 AUC on clear rejects and the range under all possible assignments of ambiguous cases. Never use the ranking diagnostic to select a cutoff.
2. **Trading rule.** Require strictly higher original-hit precision and full-pool recall than Agreement, at least ten additions and positive move-scaled net R for both the additions and union. The primary cost scenario includes bid/ask spread, quote-stop overshoots and 0.05R extra per selected entry. Show fixed 1.5R exits, drawdowns and scaled totals with 0 and 0.10R extra. Use nominal target payouts and final marks on timeouts. Resample paired changes against Agreement as in experiment 1. Costs beyond spread and stop overshoots remain assumptions.

Neither test can establish forward performance. Preserve the original study, leave EAs alone and store individual decisions only under the ignored private directory.

## Result on 2026-12-25

**Reject this specialist.** The ten additions included one of the 22 missed targets and nine stops. With ten additions, at least five needed to hit the original 1.5R target for precision to exceed Agreement's 5/11. Full recall rose by 2.8 percentage points, but precision fell by 16.9 points. The additions cost 8.47R in the primary replay and the combined drawdown increased by 7.41R.

### Historical reconstruction

| Quarter scored | Earlier clear fit | Prior calibration | Scored | RF2 rejects |
|---|---:|---:|---:|---:|
| 2023 Q4 | 71 | 34 | 40 | 27 |
| 2024 Q1 | 105 | 40 | 39 | 24 |
| 2024 Q2 | 144 | 39 | 38 | 24 |
| 2024 Q3 | 182 | 38 | 41 | 23 |
| 2024 Q4 | 220 | 41 | 39 | 29 |

Of 197 reconstructed decisions, RF2 rejected 127. Excluding two ambiguous candle labels left 125 training rows with just 16 targets. On the 102 calibration rejects from 2025, the 11 highest scores set the cutoff at 0.14493705110802685. The code pins the rejection group, calibration identities and cutoff. A [subsequent audit](investigation.md#rf2-reproduction) traced the native RF2 discrepancy to rounding in one tree. Evaluation uses the archived RF2 decisions. The simulated past decisions depend on the local fit.

### January–November 2026, checked summaries for all 153 candidates

| Rule | 1.5R hits / taken | Precision | Recall of 36 | Fixed net R | Scaled net R | Scaled max drawdown R |
|---|---:|---:|---:|---:|---:|---:|
| Agreement | 5 / 11 | 45.5% | 13.9% | +0.90 | +2.90 | 3.35 |
| New additions alone | 1 / 10 | 10.0% | 2.8% | −8.22 | −8.47 | 8.47 |
| Agreement + specialist | 6 / 21 | 28.6% | 16.7% | −7.32 | −5.57 | 10.77 |
| Agreement + first recovery model | 7 / 22 | 31.8% | 19.4% | −5.77 | −3.77 | 11.86 |
| Expanded | 11 / 29 | 37.9% | 30.6% | −3.32 | +1.18 | 12.18 |

The combined scaled replay lost 4.52R with no extra charge, 5.57R at 0.05R per entry and 6.62R at 0.10R per entry. The table uses 0.05R. These are signal-order results. Broker fills, financing and account drawdown remain unverified.

With 10,000 paired resamples of 11 months, the central 95% of changes versus Agreement ranged from −40.9 to +0.3 percentage points for precision, 0 to +8.9 points for recall and −15.90R to −2.20R for scaled return. One draw had undefined precision. No recall or return draws were undefined.

### Did the model distinguish missed winners?

The specialist ranked a winner above a nonwinner 53.2% of the time among 107 rejects. The monthly resampling range of 35.9–66.0% includes chance (50%). Average precision was 22.5% (11.7–38.5%) against a 20.6% hit rate. The average precision advantage ranged from −2.6 to +12.3 percentage points. No ranking draws were undefined. The first recovery model scored 43.4% AUC and 19.3% average precision on these same cases. The specialist's higher overall ranking did not translate into better results on the entries it selected.

The earlier 2025 candle check used 27 training rejects with five positives and a cutoff of 0.20439437853799367 from 104 calibration rejects in 2024. Among 105 evaluation rejects, 103 were unambiguous. Clear-case AUC was 0.479 and the possible AUC range was 0.479–0.484. The specialist added 18 entries with two hits and lost 13.40R. Agreement earned an estimated +1.26 to +4.01R, while the combination lost 9.39 to 12.14R. Candle estimates and the 2026 quote checks remain separate.

**Next step.** Keep Agreement as the research comparator. Retire this four-feature recovery approach. Before evaluating another rule, address RF2 build reproducibility, verify execution costs and reserve untouched dates. Changing the cutoff on these same 107 cases would not validate a new rule.

### Reproduce locally

From the repository root, with the pinned Python 3.12 environment, frozen private data and saved MT5 export available, run

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B rejected_only.py --save
.venv/bin/python -B -m unittest -v test_rejected_only test_recovery_ranking
```

Omit `--save` for aggregate JSON only. Optional CSV paths override the standard MT5 folder. Each saved run uses a fresh directory under `trading-lab/private/` with the reconstructed decisions, the 2025 and 2026 score ledgers for both models, and a summary. No broker connection or changes to the trading charts are required.
