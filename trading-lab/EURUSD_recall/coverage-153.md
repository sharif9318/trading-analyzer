# EURUSD quote coverage and refit audit, 2026-12-25

## Evidence

The archived XMGlobal-MT5 5 study has 101,829 M15 bars and 25,459 H1 bars from November 2022 through December 8, 2026. The signal audit has 610 setups. There were 304 in the 2023–24 training period, 153 in 2025 calibration and 153 in the previously inspected January–November 2026 evaluation. The history beyond November supplied no additional evaluation cases here.

The running terminal had files open under the standard Wine installation. Its earlier Targets46 export matched the archive byte for byte. No Skipped107 exports were found. Regenerating the skipped reader and dashboard in a scratch copy reproduced both files byte for byte. The reader checks 2,140 bars on 107 skipped setups and requires a connected demo EURUSD M15 bid chart. Native compilation and historical retrieval remain pending. The GOLD cache link pointed to an unavailable volume during this check. Check the mount before using GOLD history.

## Frozen comparison

The first eligible M15 breakout close uses the completed hourly EMA50. Entry is at the next bar, with a 20-bar horizon. The original 1.5R hit determines precision and recall regardless of exit choice. RF2 uses breakout and hourly EMA distances. Agreement requires the logistic cutoff too. Expanded adds forest picks that meet the top-decile RF2 cutoff calculated across all 2025 calibration candidates. Follow-through requires RF2 and the half-R model cutoff of 0.35657253.

| Rule | Hits / taken | Precision | Recall of 14 | Fixed net R | Scaled net R | Scaled max drawdown R |
|---|---:|---:|---:|---:|---:|---:|
| Forest | 14 / 46 | 30.4% | 100% | −14.02 | −9.27 | 20.52 |
| Agreement | 5 / 11 | 45.5% | 35.7% | +0.90 | +2.90 | 3.35 |
| Expanded | 11 / 29 | 37.9% | 78.6% | −3.32 | +1.18 | 12.18 |
| Follow-through | 5 / 15 | 33.3% | 35.7% | −3.34 | −0.09 | 6.78 |

Both exits include bid/ask spread, the stop trigger quote, nominal target payouts, final quote marks on timeouts and an illustrative 0.05R extra per entry. Drawdown is the largest peak-to-trough decline in cumulative signal R in entry order, starting at zero. Actual fills, fees, slippage, financing, sizing and account drawdown remain unverified. Expanded gained six hits over Agreement but reduced precision. Follow-through tied Agreement on recall and missed its 70% recall goal.

Only the 46 forest cases have checked summaries. With 107 unknowns there are 14–121 possible target hits in the full universe. Forest recall on quote evidence alone is bounded by 11.6–100%. The separate candle estimate for the skipped cases is 22 targets, 82 stops and three ambiguous. It implies 36–39 total hits and 35.9–38.9% forest recall. These are ordering bounds for a candle proxy, not statistical confidence intervals.

## Reproduce

Run from the Git root. The first command uses only the frozen dashboard. The second reads all matching files in the standard Wine folder. The third shows how to specify another folder.

```bash
node trading-lab/report-153.cjs
node trading-lab/report-153.cjs --mt5
node trading-lab/report-153.cjs /path/to/Files/EURUSDSkipped107_*.csv
node --test trading-lab/test-*.cjs
```

The report validates batches together with the dashboard reader. Unresolved IDs are local to the skipped script. A failed attempt stays in the attempt count after a successful retry, which removes that case from the unknown count. Conflicting checked records stop the run. A 1.5R timeout is a known non-hit and keeps its final mark for that exit. Missing and failed cases widen the full-pool recall bounds. The take-all return and drawdown remain unavailable until all 153 summaries are checked. The candle comparison stays fixed. No import changes the original filters.

## Refit discrepancy

Python 3.12.16 on macOS arm64 with the four pinned libraries passed `verify.py` and the six follow-through tests. Both `run.py` and `followthrough.py` stopped in a scratch copy on the 2026 RF2 score checks. The largest absolute difference was 0.000710165485 across 153 differing scores. The RF2 cutoff changed from 0.1524083794 to 0.1520986136. Repeated local fits agreed. The 2025 check reproduced RF2 scores exactly. The cause of the 2026 difference is unresolved.

Run `audit_refit.py` in this folder with a pinned Python 3.12 interpreter. It reports differences without rewriting outputs and exits nonzero on RF2 score drift. Both the archived and locally derived thresholds gave identical decisions across all four rules. Move-scaled targets matched across 153 entries and all quote metrics matched. Keep the archive frozen. Compare the original and local builds and per-tree predictions before using a refit for new dates.

## Next decision

Use the [skipped-case instructions](../README.md#check-the-skipped-signals) to obtain the missing summaries. Resolve failed ranges before ranking alternatives. A further filter restricted to RF2 cannot recover a winner RF2 omitted. Compare a rule that can admit skipped setups with Agreement and report Expanded alongside it. Freeze the comparator, available features, cutoffs, cost assumptions and minimum sample before evaluating unseen dates. Require higher precision and full-pool recall on the same candidates and positive net R after measured costs. Report drawdown, sample size and uncertainty. Leave the demo EAs unchanged.
