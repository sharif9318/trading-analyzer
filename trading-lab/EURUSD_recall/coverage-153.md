# EURUSD quote coverage and refit audit, 2026-12-25

## Evidence

The archived XMGlobal-MT5 5 study has 101,829 M15 bars and 25,459 H1 bars from November 2022 through December 8, 2026. The signal audit has 610 setups. There were 304 in the 2023–24 training period, 153 in 2025 calibration and 153 in the previously inspected January–November 2026 evaluation. The history beyond November supplied no additional evaluation cases here.

The user ran the skipped reader on December 25. The active Wine installation contained the compiled script and one Skipped107 export. Its reader source and the earlier Targets46 export matched their archives byte for byte. All 107 new summaries passed the identity, target, history and outcome checks, with zero unresolved cases. Together the two exports report 3,332,410 quote observations across 153 setups. These are consistency checks on summaries. Raw quote completeness and executable fills remain unverified.

The 107 skipped setups produced 22 original 1.5R targets, 85 stops and no timeouts. Of 22 apparent candle targets, 21 hit and one stopped. One of three ambiguous setups hit and two stopped. All 82 candle stops remained stops. Thus the original count of 22 clear candle targets happened to match the quote count even though the winners differed. Use quote outcomes for this comparison and preserve the separate candle labels.

## Frozen comparison

The first eligible M15 breakout close uses the completed hourly EMA50. Entry is at the next bar, with a 20-bar horizon. The original 1.5R hit determines precision and recall regardless of exit choice. RF2 uses breakout and hourly EMA distances. Agreement requires the logistic cutoff too. Expanded adds forest picks that meet the top-decile RF2 cutoff calculated across all 2025 calibration candidates. Follow-through requires RF2 and the half-R model cutoff of 0.35657253.

| Rule | Hits / taken | Precision | Recall of 14 | Recall of 36 | Fixed net R | Scaled net R | Scaled max drawdown R |
|---|---:|---:|---:|---:|---:|---:|---:|
| Forest | 14 / 46 | 30.4% | 100% | 38.9% | −14.02 | −9.27 | 20.52 |
| Agreement | 5 / 11 | 45.5% | 35.7% | 13.9% | +0.90 | +2.90 | 3.35 |
| Expanded | 11 / 29 | 37.9% | 78.6% | 30.6% | −3.32 | +1.18 | 12.18 |
| Follow-through | 5 / 15 | 33.3% | 35.7% | 13.9% | −3.34 | −0.09 | 6.78 |
| All skipped | 22 / 107 | 20.6% | 0% | 61.1% | −59.40 | −60.38 | 61.83 |
| All eligible | 36 / 153 | 23.5% | 100% | 100% | −73.42 | −69.65 | 72.19 |

Both exits include bid/ask spread, the stop trigger quote, nominal target payouts, final quote marks on timeouts and an illustrative 0.05R extra per entry. Drawdown is the largest peak-to-trough decline in cumulative signal R in entry order, starting at zero. Actual fills, fees, slippage, financing, sizing and account drawdown remain unverified. Expanded gained six hits over Agreement but reduced precision. Follow-through tied Agreement on recall and missed its 70% recall goal.

Recall of 14 counts only captured winners among the original forest selections. Recall of 36 counts winners from all 153 eligible entries. A rule confined to the original forest picks cannot exceed 38.9% full recall on these dates.

## Archived rules that could take skipped signals

The [original design](design.md) also scored four rules across the whole EMA pool. The calibration used 2025 precision with a 25% lower-bound recall floor and selected the blend of RF2 and logistic score percentiles. The report checks the archived 2026 decisions against those cutoffs without refitting. The table shows every alternative, with the same cost and exit assumptions as above.

| Rule | Hits / taken | Hits / taken outside RF2 | Precision | Recall of 36 | Fixed net R | Scaled net R | Scaled max drawdown R |
|---|---:|---:|---:|---:|---:|---:|---:|
| Blend | 6 / 15 | 2 / 4 | 40.0% | 16.7% | −0.87 | +2.38 | 9.57 |
| Context logistic | 22 / 90 | 14 / 60 | 24.4% | 61.1% | −40.66 | −36.91 | 44.57 |
| Context forest | 23 / 94 | 11 / 52 | 24.5% | 63.9% | −42.57 | −36.07 | 44.58 |
| Two-stage | 11 / 40 | 7 / 25 | 27.5% | 30.6% | −14.88 | −11.63 | 18.57 |

Against Agreement, the blend gained one winner overall. Its full recall rose by 2.8 percentage points, precision fell by 5.5 points and scaled drawdown rose from 3.35R to 9.57R. It missed the calibration recall floor. None of these rules improved both metrics against Agreement. Only four blend decisions occurred outside RF2. This small retrospective comparison cannot establish a repeatable recovery rate.

## Extra cost per round trip, 2026-12-25

Another check replaces the 0.05R charge with a constant number of extra pips per round trip. Divide this cost by each entry's checked initial risk in pips. The bid/ask quotes already reflect spread and the replay keeps stop overshoot. The break-even charge equals total R before extra costs divided by the sum of reciprocal risk distances in pips. A loss at zero extra charge has no nonnegative break-even value.

| Rule with scaled exits | Entries | Before extra R | At 0.25 pip | At 0.50 pip | At 1 pip | Break-even extra pips |
|---|---:|---:|---:|---:|---:|---:|
| Agreement | 11 | +3.45 | +3.00 | +2.55 | +1.65 | 1.913 |
| Expanded | 29 | +2.63 | +0.74 | −1.15 | −4.92 | 0.348 |
| Follow-through | 15 | +0.66 | +0.07 | −0.52 | −1.70 | 0.280 |
| Blend | 15 | +3.13 | +2.57 | +2.01 | +0.89 | 1.400 |
| All skipped | 107 | −55.03 | −62.51 | −69.98 | −84.94 | None |

At 0.50 pip, scaled drawdown was 3.49R for Agreement and 13.60R for Expanded. Agreement with fixed exits broke even at 0.803 pip. The script reports both exit types and drawdowns for each cost. These charges are hypothetical. The 11 Agreement selections are a small historical sample. Fees, fills and slippage remain unverified, and this arithmetic does not simulate delayed entries or changed barrier order.

## Reproduce

Run from the Git root. The first command uses only the frozen dashboard. The second reads all matching files in the standard Wine folder. The third shows how to specify another folder.

```bash
node trading-lab/report-153.cjs
node trading-lab/report-153.cjs --mt5
node trading-lab/report-153.cjs /path/to/Files/EURUSDSkipped107_*.csv
node --test trading-lab/test-*.cjs
```

The report validates batches together with the dashboard reader. Unresolved IDs are local to the skipped script. A failed attempt stays in the attempt count after a successful retry, which removes that case from the unknown count. Conflicting checked records stop the run. A 1.5R timeout is a known non-hit and keeps its final mark for that exit. Missing and failed cases widen the full-pool recall bounds. The report only calculates the additional comparisons once all 153 summaries are checked. It requires the original local `results/all_2026.csv` and `results/calibration.csv` for these comparisons. The original 46-case dashboard and its initial candle estimates remain unchanged. The browser can import the new export under **Research → What did the forest miss?** for the current session.

## Refit discrepancy

Python 3.12.16 on macOS arm64 with the four pinned libraries passed `verify.py` and the six follow-through tests. Both `run.py` and `followthrough.py` stopped in a scratch copy on the native 2026 RF2 score checks. The largest absolute difference was 0.000710165485 across 153 differing scores. The RF2 cutoff changed from 0.1524083794 to 0.1520986136. Repeated local fits agreed. The 2025 check reproduced RF2 scores exactly.

Run `audit_refit.py` in this folder with a pinned Python 3.12 interpreter. It reports differences without rewriting outputs and exits nonzero on RF2 score drift. Both the archived and locally derived thresholds gave identical decisions across all four rules. Move-scaled targets matched across 153 entries and all quote metrics matched. The [split audit](investigation.md#rf2-reproduction) traced this to one tied root split. Run `rf2_parity.py` for the separate-rounding reference that recovers all 306 annual scores. Keep the archive frozen.

## Follow-up

The [Agreement plus recovery experiment](recovery.md) separately calibrated a rule for RF2 rejects. It recovered two additional hits at the expense of lower precision and negative combined net R. The [reject-only fit](rejected_only.md) and [closed-bar feature comparison](investigation.md) also failed. Keep Agreement as the comparator and measure actual costs before a forward test. Do not use the 22 known missed winners to tune another threshold. Leave the demo EAs unchanged.
