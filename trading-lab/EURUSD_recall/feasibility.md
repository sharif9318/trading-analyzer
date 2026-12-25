# EURUSD first-quote feasibility, December 25, 2026

## Plan frozen before collecting the second quotes

The [loss audit](loss_diagnostic.md) found nine immediate stops. Removing
them retrospectively would give the strategy information unavailable when
it made its decision. Test whether checking the spread first still avoids
losses once both arms have to wait for another quote.

Use all 310 previously examined 2024–25 EMA opportunities and the same
annual expanding and rolling 12-month Agreement decisions. Keep all skips.
No refit for selection, threshold search, changes to the stop formula or
new 2026 comparison. Keep 2027 reserved. This is an execution diagnostic.

1. Freeze the M15 signal at its close. At the next bar's first bid and
   ask, compute entry as ask for longs or bid for shorts. Risk in price
   units is the greater of 0.75 × signal ATR14 and the directional entry
   distance beyond the range boundary. Reject if spread divided by that
   risk is at least one, using the existing 1e-10 R stop tolerance.
   This decision uses only that first quote and the frozen inputs.
2. Replay the original first-quote trade as a timing reference. Check
   against every overlapping successful Development310 summary. Compare
   an unrestricted entry with the filter on **the very next quote**,
   strictly later and within the first 30 seconds of the original bar.
   Do not wait for a better price. Recompute entry, risk, stop and 1.5R
   target on that quote for both arms. Include an immediate stop there,
   even if the opening quote passed. Replay rejected entries too.
3. Keep the original 20 M15 bars and deadline. Exit longs on bid, shorts
   on ask. Pay 1.5R on target, use observed stop overshoot and mark
   timeouts on the final quote. Spread is embedded. Deduct 0.05R per
   entry or, separately, 0.50 pip divided by that entry's risk in pips.
   These are illustrative scenarios. A subsequent historical quote cannot
   establish a fill, minimum stop distance, latency or actual fees.
4. Require the same demo broker, instrument and chart, all 6,200 bid
   candle checks across the full study, complete provider responses and
   valid strictly ordered quotes even after exit. Both timestamps must
   be less than 30 seconds from bar open. Late, invalid, incomplete and
   tied data remain unknown. Failed or missing rows cannot stand in for
   skipped trades or losses. Never mix two batches to create a pair.
   Conflicting checked evidence stops the audit.

## Scorecard and decision

Report paired coverage, changes in delay, spread, risk and immediate
stops, counts, target precision, recall, gross and costed R, and maximum
drawdown in entry order from zero. Report pooled and annual results for
all opportunities, then each fixed Agreement selection. Recall always
uses **all** pool winners at the same entry time, including those vetoed.
Separate the timing effect from the effect of the filter. Label partial
comparisons as checked only and preserve uncertainty in the full pool.

Treat the gate as useful for further execution research only with full
coverage, fewer immediate stops, zero lost later targets, improved net R
under both charges and no increase in drawdown under either charge in
each year on the full pool. Report Agreement separately. A veto alone
cannot improve recall against the same later entries. Even a successful
cost reduction cannot meet the joint selection objective. That requires
a separate study with higher precision **and** recall, positive costed
returns and independent evaluation. No change to the demo EAs.

## Collection and verification

On December 25 the isolated MetaEditor compile reported zero errors and
zero warnings. The generated source and compiled script were copied
without overwriting any files to the active terminal's MQL5/Scripts
directory and compared byte for byte. Use the separate connected
XMGlobal-MT5 5 **demo EURUSD M15 bid chart**. Refresh Navigator → Scripts
and run `CheckEURUSDFeasibility310` once, cases 1 through 310. It writes
a new local `EURUSDFeasibility310_*.csv` in MQL5/Files. No EA changes or
orders are involved. Preserve the original Development310 files.

The CSV records the signal bar's opening label (`signal_seconds`), its
close and scheduled entry (`entry_seconds`), and the actual first and
next tick times in milliseconds. Use the original broker labels. The
first trace shares the Development310 columns except for the study name.
The second trace adds the same nine price, time and outcome fields with
the prefix `next_`. Failed cases carry no priced trace. Each checked
pair comes from a single read of the same quote stream.

From the study directory, the local audit reads existing CSVs without
starting a terminal or fetching quotes.

```bash
.venv/bin/python -B feasibility.py --mt5 --save
.venv/bin/python -B -m unittest -v test_feasibility test_feasibility_metrics test_feasibility_engine
```

For copies elsewhere, pass paired files with `--files` and the original
summaries with `--reference`. Each save with checked observations creates
a new ignored `trading-lab/private/feasibility-*/` with `pairs.csv` and
`summary.json`. Keep those and the generated reader private. Rebuild the
source using `.venv/bin/python -B build_feasibility.py` if needed. It
requires the verified local inputs and refuses to replace a changed reader.

An incomplete import returns nonzero and reports retry ranges. Preserve
older batches. Identical checked retries count once. A valid pair can
resolve an earlier failure. A disagreement with a checked pair or an
overlapping original first trace blocks scoring. With no verified
reference overlap the replay cannot pass. Candidate counts include
unknowns. Precision, recall and costed R point estimates use only paired
observations. Bounds allow either gate decision for missing pairs. The
return ceilings allow 1.5R per missing selection before costs and omit
the half-pip charge for unknown risk. There is no assumed downside floor.

## Results on December 25, 2026

**Keep this in research.** Checking the opening spread avoided nine
losses and preserved all 55 confirmed next-quote targets. Neither
Agreement selection improved recall or achieved positive pooled returns.
The full-coverage requirement remains unmet.

The user ran the paired reader once on all 310 development opportunities.
All 308 checked first traces matched the prior export field for field apart
from the study name. The two readers failed the ordering guard at the
same positions for cases 61 and 163, on bars 9 and 14 respectively.
The guard covers out-of-range, tied and reversed timestamps. The summaries
cannot distinguish those causes. Leave both outcomes unknown. Both
Agreement rules skipped both, so every Agreement selection is priced.

### Timing and filter effects

The median wait between first and next quotes was 124 ms. The median
arrival from the scheduled opening was 142 ms for the first quote and
349.5 ms for the next. Spread widened for 123, narrowed for 104 and
stayed the same for 81. Initial risk changed for 115. The median spread
was 2.00 pips and median risk was 4.30 pips at both entry times.

| Checked opportunities | 2024 | 2025 | Pooled |
|---|---:|---:|---:|
| Paired / eligible | 156/157 | 152/153 | 308/310 |
| Median interval, ms | 153 | 107.5 | 124 |
| Wider / narrower spread | 61/57 | 62/47 | 123/104 |
| Changed initial risk | 65 | 50 | 115 |
| Immediate stops, first / next / filtered | 8/7/0 | 1/1/0 | 9/8/0 |
| Next minus first, 0.05R extra | +2.03R | −0.12R | +1.91R |
| Filtered minus next, 0.05R extra | +9.53R | +1.40R | +10.94R |
| Filtered minus next, 0.50 pip extra | +11.20R | +1.45R | +12.65R |

Waiting one quote exchanged a stop for a target and a target for a stop,
both in 2025. The remaining labels stayed the same. The delay alone
improved pooled net R but lost ground in 2025. All nine entries rejected
by the filter were shorts that stopped on the later replay. Eight stopped
immediately and one stopped later. The other 299 checked entries had
55 targets, 241 stops and three timeout marks. Filtered precision rose
by 0.54 percentage points and checked recall was unchanged.

The two unknowns can add at most 2 × 1.45R net at the fixed extra charge.
Even if both passed the gate and won, the filtered total would be at most
−175.89R. If both were vetoed winners instead, the filter would still
save about 8.04R pooled versus the same later entry, but full recall
would fall to 55/57. These are separate scenarios. The annual conditions
remain unverified, especially in 2025 where the observed saving was only
1.40R. No candle labels or nominal stop losses were substituted.

### Scorecards

First is the original reference. Next and Filtered share the same later
entry, risk and exit path. Figures are in R on checked pairs. Gross
includes spread and stop overshoot. A adds 0.05R per entry and B replaces
it with 0.50 pip. DD is maximum drawdown in signal order. Precision uses
the checked selections. Full recall includes both unresolved cases in
its bounds and uses all eligible targets at that entry time. Totals and
differences are rounded independently.

#### All EMA opportunities

| Dates | Entry | Hits/taken | Precision | Full recall | Gross | Net A | DD A | Net B | DD B |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Pooled | First | 55/308 | 17.9% | 100% | −176.23 | −191.63 | 192.02 | −213.66 | 213.84 |
| Pooled | Next | 55/308 | 17.9% | 100% | −174.33 | −189.73 | 190.11 | −211.85 | 212.02 |
| Pooled | Filtered | 55/299 | 18.4% | 96.5–100.0% | −163.84 | −178.79 | 179.18 | −199.19 | 199.37 |
| 2024 | First | 20/156 | 12.8% | 100% | −111.01 | −118.81 | 119.19 | −133.50 | 133.68 |
| 2024 | Next | 20/156 | 12.8% | 100% | −108.98 | −116.78 | 117.16 | −131.62 | 131.80 |
| 2024 | Filtered | 20/148 | 13.5% | 95.2–100.0% | −99.84 | −107.24 | 107.63 | −120.42 | 120.60 |
| 2025 | First | 35/152 | 23.0% | 100% | −65.23 | −72.83 | 75.73 | −80.15 | 82.96 |
| 2025 | Next | 35/152 | 23.0% | 100% | −65.35 | −72.95 | 75.85 | −80.22 | 83.02 |
| 2025 | Filtered | 35/151 | 23.2% | 97.2–100.0% | −64.00 | −71.55 | 74.45 | −78.77 | 81.57 |

#### Expanding Agreement

| Dates | Entry | Hits/taken | Precision | Full recall | Gross | Net A | DD A | Net B | DD B |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Pooled | First | 17/61 | 27.9% | 29.8–30.9% | −18.50 | −21.55 | 22.34 | −22.13 | 22.91 |
| Pooled | Next | 17/61 | 27.9% | 29.8–30.9% | −16.50 | −19.55 | 20.34 | −20.24 | 21.03 |
| Pooled | Filtered | 17/60 | 28.3% | 29.8–30.9% | −15.26 | −18.26 | 19.05 | −18.86 | 19.64 |
| 2024 | First | 4/26 | 15.4% | 19.0–20.0% | −17.57 | −18.87 | 19.27 | −19.14 | 19.53 |
| 2024 | Next | 4/26 | 15.4% | 19.0–20.0% | −15.55 | −16.85 | 17.25 | −17.24 | 17.63 |
| 2024 | Filtered | 4/25 | 16.0% | 19.0–20.0% | −14.32 | −15.57 | 15.97 | −15.85 | 16.24 |
| 2025 | First | 13/35 | 37.1% | 36.1–37.1% | −0.93 | −2.68 | 7.63 | −2.99 | 7.92 |
| 2025 | Next | 13/35 | 37.1% | 36.1–37.1% | −0.94 | −2.69 | 7.64 | −3.00 | 7.93 |
| 2025 | Filtered | 13/35 | 37.1% | 36.1–37.1% | −0.94 | −2.69 | 7.64 | −3.00 | 7.93 |

The filter removed just one stop. At the same later price it saved
1.28R in scenario A and 1.39R in B. Precision rose 0.46 percentage
points. It recovered no additional winners.

#### Rolling 12-month Agreement

| Dates | Entry | Hits/taken | Precision | Full recall | Gross | Net A | DD A | Net B | DD B |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Pooled | First | 14/49 | 28.6% | 24.6–25.5% | −12.26 | −14.71 | 15.23 | −16.42 | 16.60 |
| Pooled | Next | 14/49 | 28.6% | 24.6–25.5% | −12.35 | −14.80 | 15.25 | −16.63 | 16.74 |
| Pooled | Filtered | 14/49 | 28.6% | 24.6–25.5% | −12.35 | −14.80 | 15.25 | −16.63 | 16.74 |
| 2024 | First | 5/26 | 19.2% | 23.8–25.0% | −13.93 | −15.23 | 15.23 | −16.60 | 16.60 |
| 2024 | Next | 5/26 | 19.2% | 23.8–25.0% | −13.95 | −15.25 | 15.25 | −16.74 | 16.74 |
| 2024 | Filtered | 5/26 | 19.2% | 23.8–25.0% | −13.95 | −15.25 | 15.25 | −16.74 | 16.74 |
| 2025 | First | 9/23 | 39.1% | 25.0–25.7% | 1.67 | 0.52 | 5.47 | 0.18 | 5.66 |
| 2025 | Next | 9/23 | 39.1% | 25.0–25.7% | 1.60 | 0.45 | 5.53 | 0.11 | 5.72 |
| 2025 | Filtered | 9/23 | 39.1% | 25.0–25.7% | 1.60 | 0.45 | 5.53 | 0.11 | 5.72 |

The filter changed no selections. A small positive result in 2025 left
the two-year total negative under both charges. The cost reduction on
the full pool mostly came from cases both Agreement models already skipped.

### Decision and next step

An independent calculation using decimal arithmetic reproduced the
pooled and annual results from the saved exports. The earlier Agreement
decisions matched. The importer returned nonzero as designed because
two pairs remain unknown. Keep the original files and strict ordering
guard. Further diagnosis of the two windows would need a timestamp
diagnostic that distinguishes the three failure modes. Another full
replay of the same data is unnecessary.

Prioritize signal quality. The local inventory found no 2021–23 entries
in the five standard quote-summary CSVs in MQL5/Files and no matching
monthly EURUSD tick cache files for those years on server 5. Broker
availability is still unknown. Check historical quote availability for
the 439 earlier setups before training a new ranking model. Compare
the candle labels used for training with bid/ask outcomes, including skipped
opportunities, then freeze any new comparison on the same entry timing,
costs and chronological splits. The 2024–25 sample remains development
data. Keep 2027 reserved and leave both demo EAs unchanged.
