# EURUSD entry timing study, 2026-12-25

## Plan fixed before computing delayed outcomes

Does a return to the broken range boundary followed by a close back outside
improve entry selection? A touch gives the market a chance to reject the break.
Waiting also forfeits the first 15 minutes of any sustained move. Test that
tradeoff on the 310 previously studied EURUSD EMA candidates in the eight
broker quarters of 2024–25. These are development dates. Do not score this
rule on 2026, on newly exported history or on the reserved 2027 period.

1. Keep the first breakout, boundary, side and completed H1 EMA gate exactly
   as archived. Use the same quarterly Agreement decisions as the
   [development screen](investigation.md), including its purged training and
   calibration cutoffs. Reproduce the original immediate-entry control first.
2. For **every** candidate, wait for the M15 candle starting at the original
   entry time to close. For a long, require its bid low at or below the
   boundary and its bid close strictly above. Reverse for shorts. An exact
   closing touch fails. No second attempt, model score or additional filter.
   Ignore any target or stop an earlier entry would have reached during
   this observation. Record all decisions before joining delayed outcomes.
3. At the following M15 open, reprice every candidate, including every skip.
   Use that bar's bid open and spread proxy for ask. Long entries use ask
   and exits bid, shorts the reverse. Update the signal ATR14 once with the
   completed observation's true range. Recalculate risk as the larger of
   0.75 updated ATR and the directional distance from entry to the frozen
   boundary. Use a new 20-bar horizon, fixed +1.5R target, −1R stop including
   opening gaps, and final mark for timeouts. Fail the run on a missing
   window or a window crossing a quarterly boundary. Never impute an outcome.
4. The primary comparator applies Agreement's original flags at the **same
   delayed open**. For both rules, precision is delayed targets per selection.
   Full recall divides by all delayed targets among the 310 candidates.
   Report bounds for same-bar ambiguity. Immediate Agreement uses its own
   original labels and serves as a separate timing and economic check. Never
   credit the retest rule with a target that occurred before it could enter.
5. Report net R, signal-order drawdown from zero, sample size and quarterly
   consistency. Include estimated spread once. Use 0.05R extra per selection,
   with zero extra and a replacement 0.50 pip per round trip as sensitivities.
   Also describe delayed target rates for closes back inside or on the range
   boundary and for closes outside without a touch. These are diagnostics only.
6. Require at least 30 retest entries, precision and full recall strictly
   above same-time Agreement even comparing lower bounds to upper bounds,
   positive lower-bound returns in both paid scenarios and higher conservative
   net R than immediate Agreement at 0.05R. Failure retires this specification.
   No threshold search or alternate entry window. Passing would only justify
   a quote replay on matching delayed windows.

## Results on 2026-12-25

**Retire the one-bar retest.** It improved full recall but reduced precision
relative to same-time Agreement even if all four ambiguous selected candles
hit their targets. It lost at least 9.60R with no extra charge. Only three
of eight quarters were positive at the lower bound with 0.05R extra.

| Entry | Targets / taken | Precision | Full recall | Net R at 0.05R extra | Max drawdown R | Net R at 0.50 pip extra |
|---|---:|---:|---:|---:|---:|---:|
| Original Agreement | 15 / 44 | 34.1% | 22.7–25.9% | −6.66 | 11.94 | −8.30 |
| Delayed Agreement | 16 / 44 | 36.4% | 21.9–23.5% | +1.23 | 10.50 | −0.28 |
| Delayed retest | 20–24 / 72 | 27.8–33.3% | 29.0–33.3% | −23.20 to −13.20 | 16.10–24.65 | −28.60 to −18.60 |

Drawdown uses 0.05R extra. The two extra charges are separate alternatives.
The immediate pool had 58 clear targets and eight ambiguous candles. The
delayed pool had 68 clear targets and five ambiguous candles. For the retest
the conservative recall is 20/69, counting the one ambiguous skip as a hit.
The favorable bound is 24/72. All 310 delayed paths agreed with independent
price-level checks on risk, exit bar, outcome and return bounds.

Among the 136 closes outside without touching the boundary, 31 or 32 reached
the new target (22.8–23.5%). Only 17 of 102 closes back on or inside the
boundary reached it (16.7%). The retest selected a larger fraction of winners
than either of these groups, yet failed both financial criteria.

### Timing sensitivity inspected after the comparison

Holding the 44 Agreement selections fixed, a one-bar delay retained ten
original winners, lost five and gained six. Five timeouts contributed +2.43R
in candle marks before charges. Five quarters were positive at 0.05R extra.
Removing each quarter in turn without refitting gave totals from −2.88R to
+7.53R, positive in only four of eight subsets. This sensitivity check did
not change the decision rule. The small positive total is fragile and the
2026 original-entry quote summaries cannot validate delayed fills.

## Quote and session evidence

The [quote audit](../quote-audit.cjs) separately matched the 46 original
and 107 skipped 2026 summaries. First quotes arrived a median 150 ms after
the nominal bar open. None matched that millisecond, 32 took at least a
second and the maximum was 19.191 seconds. The research reader accepts the
first ordered quote within 30 seconds subject to bid-bar checks. Keep the
backend's exact-time requirement separate. Quote arrival delay does not
measure order latency.

The median entry spread was 2.0 pips. First quotes had wider spreads than
the signal bar on 94 cases and the entry bar on 97 cases. The rest were equal.
The median excess was 0.1 pip and the 95th percentile was 0.5 pip against
either estimate. Initial risk changed on 14 longs. The 117 original stops
exceeded the nominal stop by 2.77R in total. This evidence argues for checking
bid/ask data directly. Adding the same spread again would double count it.
Neither commissions nor executable slippage can be inferred from these files.

The session audit compared timestamps in both timeframes from January 2023
through November 2026. Of 1,021 weekdays, 1,010 had complete reference and
scan windows. Six missing weekdays and five late starts coincide with
Christmas or New Year patterns but lack independent calendar confirmation.
Both grids agree. Fifteen weekend dates had data outside the studied hours.
The older EURUSD script specifies a last trigger opening at 16:45. The archive
cannot distinguish that limit from 16:00. The later first breaks up to 16:45
all failed the EMA gate, and a 17:00 extension would add two absent signals.

## Earlier history export

The existing three local bar pairs were duplicates. The MT5 cache suggests
earlier data may be available. The standalone [history reader](ExportEarlierEURUSD.mq5)
requests January 2021 through November 2022 by broker month. November 2022
overlaps the existing archive. MetaEditor produced a binary with zero errors
and warnings in an isolated temporary Wine prefix. The source and compiled
script were copied without overwriting files into the standard MQL5/Scripts
folder. No terminal chart or EA was changed.

1. On a separate EURUSD M15 bid chart on the connected XMGlobal-MT5 5 demo,
   refresh Navigator → Scripts and run **ExportEarlierEURUSD** once. Leave the
   EA charts and account settings alone. The script requests only bar history.
2. Check for the success message in Experts. Keep every export local in
   MQL5/Files. The manifest is published last. A partial file or a pair
   without its manifest is insufficient. The reader stops if the server
   returns a nonzero error even with a positive count.
3. Run the validator below. Multiple completed runs require one explicit
   `--manifest` path instead of `--mt5`. It checks batch identity and counts,
   all 23 months, M15 to H1 OHLC and tick volume agreement, exact November
   overlap including spread, and weekday coverage through the latest delayed
   exit. Unresolved sessions give a nonzero status even for plausible holidays.
   Review those separately. The validator never merges bars or scores outcomes.

The December 25 export succeeded. See the [coverage review](earlier_history.md)
for the 268 earlier EMA setups and the three resolved calendar exceptions.
The [annual evaluation](chronology.md) uses the expanded history and leaves
the rejected retest rule unchanged. No repeat export is needed. Keep 2027 reserved.

## Reproduce

Run from the repository root. The final command requires the newly completed
export. The optional `--save` flag on the entry study retains a private ledger
for all 310 candidates including skipped setups, control scores, both entry
times and both sets of returns. It creates a new directory per run.

```bash
node trading-lab/quote-audit.cjs --mt5
cd trading-lab/EURUSD_recall
.venv/bin/python -B session_audit.py
.venv/bin/python -B entry_retest.py
.venv/bin/python -B -m unittest discover
.venv/bin/python -B earlier_history.py --mt5
```
