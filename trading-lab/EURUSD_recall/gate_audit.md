# Does the logistic filter improve RF2 selections?

## Development audit, December 25, 2026

**Keep Agreement as a research comparator.** The logistic filter reduced
losses and increased pooled precision. Its precision benefit varied across
years and it removed many winning signals. Both filtered approaches lost
money on the full development sample.

This is a descriptive check of the [annual training-window experiment](training_windows.md).
It uses the same 310 XMGlobal-MT5 5 EURUSD EMA opportunities in 2024–25,
including all skipped entries. Reproduce the four frozen annual fits and
require the saved fingerprint of entry times, sides and all selection flags.
Use the previous 12 months for the two upper-third score cutoffs, including ties.
Agreement keeps an RF2 selection only if the logistic score also passes.
We kept the decisions fixed throughout. No threshold search or new selection rule.

### Candle estimates

The 310 candidates include 58 clear 1.5R targets and eight uncertain
same-bar outcomes. Precision divides hits by selections. Recall divides
hits by targets across the full pool. The ranges allow both possible
orderings and use the same outcome for each entry across rules. These
are bounds on ordering uncertainty only.

| Annual training | Rule | Hits / taken | Precision | Full recall | Net R at 0.05R | Max drawdown R | Net R at 0.50 pip |
|---|---|---:|---:|---:|---:|---:|---:|
| Expanding | RF2 | 26–29 / 107 | 24.3–27.1% | 41.3–47.5% | −44.21 to −36.71 | 36.71–44.21 | −48.36 to −40.86 |
| Expanding | Agreement | 17–19 / 61 | 27.9–31.1% | 26.6–31.7% | −18.41 to −13.41 | 14.94–19.21 | −19.03 to −14.03 |
| 12 months | RF2 | 29–32 / 110 | 26.4–29.1% | 46.0–52.5% | −40.66 to −33.16 | 33.56–41.06 | −46.69 to −39.19 |
| 12 months | Agreement | 14–16 / 49 | 28.6–32.7% | 21.9–26.7% | −14.11 to −9.11 | 12.70–14.80 | −15.86 to −10.86 |

Entry remains the next M15 open with candle spread estimates. The fixed
1.5R target, stop including gaps and 20-bar timeout mark are unchanged.
Extra charges of 0.05R per selection and 0.50 pip per round trip are
separate assumptions. Drawdown starts at zero and follows entry order at
0.05R extra. Nothing in this comparison establishes actual fills or fees.

### What the filter removed

- Under expanding training it removed 46 entries, including 36 stops, nine
  clear targets and one uncertain outcome. Precision rose 2.64–4.98
  percentage points and recall fell 13.85–16.95 points. Avoided losses
  totaled 23.30–25.80R at 0.05R extra.
- Under 12-month training it removed 61 entries, including 45 stops, 15
  clear targets and one uncertain outcome. Precision rose 1.30–4.47 points
  and recall fell 23.08–27.12 points. Avoided losses totaled 24.05–26.55R.

The filter can only remove RF2 signals. Its highest possible full recall
equals RF2's recall. A gain in precision can coexist with a large loss in
recall, especially when RF2 misses many winners before the filter runs.

### Does the return difference come from taking fewer entries?

For each period, multiply mean RF2 net R per selection by Agreement's
selection count. Subtract that reference from actual Agreement net R.
The result compares both at the same count, using 0.05R extra and the
same ambiguous outcomes. It does not control for the mix of dates or
measure statistical significance.

| Annual training | Year | Precision change in percentage points | Total net R improvement | Net R above equal-count reference |
|---|---|---:|---:|---:|
| Expanding | 2024 | −3.13 to −1.14 | +14.40 | −1.56 to −0.27 |
| Expanding | 2025 | +5.07 to +7.92 | +8.90 to +11.40 | +5.19 to +7.69 |
| 12 months | 2024 | −1.74 to +0.50 | +17.80 | −1.13 to +0.32 |
| 12 months | 2025 | +3.71 to +8.06 | +6.25 to +8.75 | +3.36 to +5.86 |

With expanding training in 2024 the filter saved 14.40R by skipping losing
exposure overall, yet the average retained entry did worse than the average
RF2 entry. Both training windows beat the equal-count reference in 2025.
Across the eight quarters of these annual fits, the precision effect was
strictly positive under all orderings in three quarters for expanding and
two for rolling. The pooled result masks year-to-year variation.

## Historical quote check, December 25, 2026

**308 of 310 passed.** The H1 attempt stopped at the chart guard before
creating a file. The M15 run requested all 310 entries. The 308 checked
summaries accounted for 9,122,819 quotes across 6,160 M15 intervals.
Cases 61 and 163 returned `unordered_or_tied_quote` on intervals 9 and
14 respectively. This status also covers ticks outside a requested
interval. The summary cannot distinguish these causes. Both outcomes
remain unknown. The 46 and 107 exports cover separate 2026 dates.

On checked entries, 55 of the 58 clear candle targets hit and three
stopped. All eight ambiguous candles stopped. The 239 other checked
candle stops and three timeouts agreed. That gives 55 targets, 250 stops
and three timeout marks on quotes. Across the 310 opportunities there
are **55–57 possible targets**. No candle outcome filled a missing quote.

First quotes arrived a median 142 ms after the nominal entry. The 95th
percentile was 3.697 seconds and the maximum 14.524 seconds. None matched
the nominal millisecond. First spreads had a median of 2.0 pips and a
95th percentile of 2.3 pips. On 261 entries they exceeded the candle
estimate and on 47 they matched it. Initial risk changed on 87 entries.
The 250 stops overshot their nominal levels by 8.97R in aggregate. The
largest individual overshoot was 2.31R.

### Coverage bounds for frozen annual decisions

The full quote comparison remains blocked. Both RF2 models selected
case 61 and skipped case 163. Both Agreement models skipped both cases,
so their missing outcomes affect only the Agreement recall denominator.
All Agreement selections have checked returns.

| Training | Rule | Targets / taken | Precision | Full recall | Net R at 0.05R | Max drawdown R | Net R at 0.50 pip |
|---|---|---:|---:|---:|---:|---:|---:|
| Expanding | RF2 | 25–26 / 107 | 23.4–24.3% | 44.6–46.4% | ≤ −47.97 | ≥ 47.97 | ≤ −51.91 |
| Expanding | Agreement | 17 / 61 | 27.9% | 29.8–30.9% | −21.55 | 22.34 | −22.13 |
| 12 months | RF2 | 28–29 / 110 | 25.5–26.4% | 50.0–51.8% | ≤ −44.45 | ≥ 44.78 | ≤ −50.25 |
| 12 months | Agreement | 14 / 49 | 28.6% | 24.6–25.5% | −14.71 | 15.23 | −16.42 |

Displayed values are rounded. Minimum recall treats only unknown skips
as hits. Maximum recall treats only unknown selections as hits. The upper
return and lower drawdown bounds use the 1.5R payout cap for unknown
selections. Drawdown uses the 0.05R charge. The alternative half-pip
ceiling charges only checked risks. Stop overshoot precludes assuming
a nominal loss on an unresolved selection.

**Decision.** No resolution of the two unknowns can reverse the pooled
loss or the precision versus recall tradeoff. At 0.05R extra, expanding
Agreement lost 18.87R in 2024 and 2.68R in 2025. Rolling Agreement lost
15.23R in 2024 and gained 0.52R in 2025. All four rules lost money over
the two years even before extra charges. Keep the models in research.

### Reader and retries

The new local `CheckEURUSDDevelopment310` reader uses the unchanged, pinned
tick engine from `CheckEURUSDTargets46.mq5`. It embeds only entry identity,
side, boundary, ATR and the 6,200 expected M15 bid bars. It does not use
the model decisions for selection. The generated source and binary are
ignored by Git. MetaEditor compiled the source in an isolated Wine prefix
with zero errors and warnings. Both copies in MQL5/Scripts were checked
against the local files. The reader has no trading operations.

1. Check existing batches first. On the connected XMGlobal-MT5 5 demo, use
   a **separate EURUSD M15 bid chart**. Confirm the tab says `EURUSD,M15`.
   Run **CheckEURUSDDevelopment310** only for the outstanding ranges.
   For a singleton set FirstCase and LastCase to the same number. Leave
   EA charts and settings alone.
2. Wait for the end message in Experts. History synchronization may take
   time and use additional disk space. Keep every
   `EURUSDDevelopment310_*.csv` in MQL5/Files. Use FirstCase and LastCase
   for retries on individual cases or ranges. A retry always writes a
   separate file. If a retry repeats the ordering failure, retain the
   uncertainty and stop repeating the same request.
3. Run the validation command below after the script has finished. It
   combines partial batches, accepts identical retries, rejects conflicting
   checked records, and keeps failed or missing summaries unknown. A
   nonzero status signals missing coverage or an invalid export. Only 310
   verified identities produce the quote scorecards. Never substitute
   candle labels for missing quote outcomes.

For each opportunity the reader requests 20 separate 15-minute intervals,
even after a trigger. A positive count with a nonzero error cannot pass.
It checks every bid OHLC against the frozen archive, requires strictly
increasing tick milliseconds, valid spreads, and a first quote before
30 seconds have elapsed. The first observed bid must match the archived
open. This allows a delay from the nominal opening time. The backend's
separate exact-time rule is unchanged.

The local validator checks summary identities, symbol, server, target,
opening quotes, risk, outcome, event order and stop or final mark.
Long entries use ask and exit at bid. Shorts reverse the sides. Keep the
first 1.5R target payout even if a stop occurs later. A stop uses its
observed quote including overshoot. A timeout uses the last exit quote.
Spread is reflected once. Arrival delay is not execution latency.
The summaries alone cannot establish historical tick completeness,
commissions, actual fills, slippage or financing.

### Reproduce locally

From the study folder, use the pinned Python environment and the existing
private history batch. The first command reproduces the candle audit. The
second reads completed MT5 files locally without starting the terminal.
The optional `--bounds` flag reports coverage bounds and checked-only
diagnostics on incomplete batches. The full scorecard stays empty and
the command returns nonzero until coverage is complete.

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B gate_audit.py
.venv/bin/python -B development_quotes.py --mt5 --bounds
.venv/bin/python -B -m unittest -v test_gate_audit test_development_quotes test_development_engine
```

Use `--files` with one or more paths in place of `--mt5` for a saved copy.
The optional `--manifest` selects a specific earlier history batch. Run
`.venv/bin/python -B build_development.py` to regenerate or check the
reader from the local pinned template and archives. A different existing
source is preserved. The synthetic C++ test exercises the shared engine
without requesting real quotes.

**Next step.** Recheck only unresolved cases. Preserve strict quote order.
If failures persist, diagnose timestamp quality separately from model
selection. Obtain independent evidence of execution charges. Keep 2027
reserved.
