# Agreement plus recovery, experiment 1

## Protocol fixed on 2026-12-25 before scoring the new rule

**Question.** Can a second model recognize enough 1.5R winners outside RF2 to improve precision and full-pool recall over Agreement, with positive returns after the stated costs? The January–November 2026 outcomes have already been inspected. This is a retrospective experiment, with no new dates or deployment.

### Decisions

- Keep the archived XMGlobal-MT5 5 EURUSD EMA candidates, first qualifying M15 close, completed H1 inputs, next-bar entry, initial risk, 20-bar horizon and target assignments. Keep every Agreement entry. Score every candidate. Add only RF2 rejects scoring at or above the frozen recovery cutoff. An RF2 pass rejected by Agreement stays out, even at a high recovery score. Each entry can be taken once.
- Hypothesis: trend alignment, participation and the shape of the breakout can distinguish opportunities the two distance features miss. Use exactly four existing closed-bar features in `study.context`: directional eight-hour EMA slope, log tick volume relative to the preceding 20 observations in the same M15 slot, directional candle body in ATR units and the six-candle range in ATR units. The model never sees the entry candle, outcome, forecast exit, RF2 score or trade excursion as an input.
- Use training-only standardization and L2 logistic regression with C = 0.1. Fit all unambiguous 2023–24 EMA candle labels. A 1.5R target is positive, a stop or timeout is negative. The archive lacks causal RF2 flags for these training years. Use the larger training sample and specialize the cutoff on later rejects instead of fitting on in-sample RF2 decisions. Purge full 20-bar windows at the two year boundaries.
- For calibration, fit the original RF2 on the same earlier clear rows. Identify the upper third of 2025 scores with the original tie rule. Use only the remaining 2025 scores to set the recovery cutoff at the lowest score in their highest 10%, rounded up, including ties. This limits additions to roughly one in ten calibration rejects. Do not use calibration outcomes to choose coverage, optimize any cutoff or rerank evaluation scores. The existing 2025 evaluation flags use a different model vintage. Use the archived RF2 and Agreement flags at evaluation, regardless of the known Mac refit score discrepancy.
- Repeat one year earlier with 2023 fit, 2024 calibration and 2025 candle evaluation as a separate diagnostic. Report ambiguity bounds. The later comparison uses all 153 checked summaries, including the earlier 46 and the 107 RF2 rejects. Reject partial data, inconsistent decisions, changed quote identities and changed target assignments.

### Scorecard and decision

- Compare Agreement, the recovery additions alone, their union and Expanded on the same dates. Always label precision and recall by the original 1.5R hit, even for scaled exits. Full recall divides by all eligible targets. Separately measure the fraction of missed winners recovered.
- Use the archived move-scaled exit as primary. Report fixed 1.5R alongside it. Use nominal target payout, stop trigger quote and final mark for timeouts. Spread is included. Subtract 0.05R per taken entry, stress at 0.10R and show zero-extra-cost totals. These are sensitivities. Actual slippage, commissions, financing and fills remain unmeasured. Drawdown is peak to trough from zero in entry-ordered cumulative R.
- Require strictly higher precision and full recall versus Agreement, positive scaled net R for both additions and combined at 0.05R extra, and at least ten added entries for a preliminary pass. Ten is a minimum reporting screen, not proof of adequate power. Report drawdown and any deterioration. Estimate paired changes using 10,000 resamples of whole broker months with replacement, seed 20261225, keeping both policies and outcomes fixed. Show 2.5th and 97.5th percentiles and count undefined ratios. This does not capture model selection uncertainty.
- Keep the rule in research regardless of the result. Do not change the rule after seeing this evaluation. Any future validation needs untouched dates and measured costs.

## Result on 2026-12-25

**Reject this recovery rule.** It kept all 11 Agreement entries and added 11 of 107 RF2 rejects. Just two of the 22 missed targets were recovered (9.1%). The other nine additions stopped. With the same number of additions as Agreement entries, the new group needed at least six hits to improve on Agreement's five. Precision fell 13.6 percentage points, full recall rose 5.6 points and scaled net return fell 6.66R. The combined drawdown increased by 8.51R.

### January–November 2026, 153 checked MT5 summaries

Training retained 297 of 304 setups with 47 positives. Seven ambiguous labels were excluded. The 2025 calibration had 102 RF2 rejects out of 153. The 11 highest-scoring rejects set the cutoff at 0.2097024724669275. This score is an operating threshold, not a measured chance of a profitable fill. The Mac RF2 refit used only for the calibration split has the [previously documented score discrepancy](coverage-153.md#refit-discrepancy). The script checks the calibration group and cutoff and keeps the archived evaluation decisions.

| Selection | 1.5R hits / entries | Precision | Recall of 36 | Fixed net R | Scaled net R | Scaled max drawdown R |
|---|---:|---:|---:|---:|---:|---:|
| Agreement | 5 / 11 | 45.5% | 13.9% | +0.90 | +2.90 | 3.35 |
| Recovery additions | 2 / 11 | 18.2% | 5.6% | −6.66 | −6.66 | 8.51 |
| Combined | 7 / 22 | 31.8% | 19.4% | −5.77 | −3.77 | 11.86 |
| Expanded | 11 / 29 | 37.9% | 30.6% | −3.32 | +1.18 | 12.18 |
| RF2 | 14 / 46 | 30.4% | 38.9% | −14.02 | −9.27 | 20.52 |

The table charges 0.05R beyond spread and quote stops. The combined scaled replay lost 2.67R even with zero extra charge. At 0.10R extra it lost 4.87R, versus +2.35R for Agreement. The recovery subset's hit rate of 18.2% was below the 20.6% hit rate for all 107 rejects. Eleven additions are too few to estimate the true hit rate precisely.

In paired resampling of 11 months, the central 95% of changes versus Agreement ranged from −38.3 to +3.8 percentage points for precision, 0 to +12.5 points for recall and −12.13R to −0.78R for scaled return. One of 10,000 resamples had undefined precision because it contained no Agreement entries. All recall and return differences were defined. The resamples reuse the same dates and fixed decisions.

### Earlier 2025 diagnostic, 153 candle setups

The independent earlier fit used 144 clear 2023 signals and calibrated on 104 RF2 rejects in 2024. The 2024 cutoff was 0.29109840777351215. All ten recovery additions in 2025 stopped, costing 10.50R after the extra charge. Agreement took 23 entries and combined took 33. Their common nine clear hits and one ambiguous outcome left full recall unchanged at 23.1–27.0%. Combined precision was 27.3–30.3%, below Agreement's 39.1–43.5%. Scaled returns fell from +1.26 to +4.01R for Agreement to a loss of 6.49–9.24R combined. These ranges reflect candle ordering uncertainty, with estimated spreads.

### Reproduce offline

From the Git root, use the local study environment created with Python 3.12 and the pinned requirements. Default input is the standard Wine MT5 Files folder. Alternatively pass one or more paths to saved Skipped107 CSVs. All 107 must validate. No MT5 connection or installation is needed with explicit files.

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B recovery.py --save
.venv/bin/python -B -m unittest -v test_recovery test_followthrough
node --test ../test-*.cjs
```

Without `--save` the program writes only aggregate JSON to stdout. Each saved run creates a new ignored directory under `trading-lab/private/` with a summary and both individual decision ledgers, including rejected scores. Quote marks in the 2026 ledger are before the extra charge. No original results are replaced.

**Next step.** Keep Agreement as the research comparator. The second model did not rank the rejected group well enough in either evaluation. For a separate hypothesis, first collect more historical candidate periods with out-of-sample RF2 decisions and verified costs. That would allow training specifically on earlier rejections and testing on later ones without reusing the 2026 winners to choose features or cutoffs.
