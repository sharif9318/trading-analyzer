# EURUSD breakout loss diagnostic, December 25, 2026

## Plan fixed before the subgroup and spread comparisons

Use all 310 original 2024–25 development opportunities. The pooled
[quote coverage and model results](gate_audit.md) have already been seen.
This is a descriptive audit of the same pool. Keep timing, target, risk,
quote validity rules and the annual Agreement decisions unchanged. No new
ranking, refit for selection, threshold search, intersections of favorable
groups or deployment. Leave 2026 out of the study and 2027 reserved.

### Pre-entry groups

Use the previously validated [expanded history](chronology.md), truncated
before 2026. Set both tertile cuts for each continuous characteristic on
all 439 eligible 2021–23 opportunities regardless of outcome. Use linear
quantiles at one and two thirds, assigning equality to the lower group.
Keep these cuts unchanged in both years. Use the original completed-bar
definitions from `study.py` and `reconstruct_signals.py`.

| Characteristic | Definition at decision time |
|---|---|
| Estimated spread burden | Completed signal spread divided by estimated initial risk at the signal close, including the long ask adjustment |
| ATR | M15 ATR14 in pips on the signal bar |
| Relative volatility | Signal ATR divided by median ATR at the same M15 time over the preceding 20 observations |
| Breakout strength | Directional distance beyond the range boundary in M15 ATR units |
| EMA distance | Directional distance of the last completed H1 close from EMA50 in H1 ATR units |
| Trend direction | H1 EMA50 change over eight observed hourly updates in the trade direction, positive versus nonpositive |
| Time of day | Signal M15 opening labels 08:00–10:45, 11:00–13:45 and 14:00–16:45 on the raw broker clock |
| Direction | Long versus short |

Freeze membership before reading outcomes. Use first quote spread and
risk only to assess what the signal estimates missed. The timing groups
make no assumptions about regional sessions or daylight saving.

### Comparisons

Report each marginal group separately, pooled and by year. Include every
skip. Compare hit rates with the rest of that year's opportunities and
count quarters in which the group has positive checked net R. For the
year-over-year change in checked hit rate, separate shifts in group shares
from changes in hit rates within groups using two-year average rates and
shares as weights. Skip that decomposition if a group is empty in either
year. The characteristics overlap, so these contributions cannot be added.

Preserve unknowns. Bound full-group hit rates and share of pool winners
under all hit/miss assignments, and show checked returns separately from
the 1.5R ceiling for unknown entries. No nominal loss floor or substitution
of candle outcomes. Reconcile checked returns to 1.5R target payouts,
nominal stops, stop overshoot, timeout marks and illustrative extra charges.
Compare 0.05R per entry with a replacement 0.50 pip charge divided by
checked initial risk in pips. Spread is already in the quote path.

As a separate sensitivity check, replay the same 310 bid candle windows
with the original spread proxy and with an artificial zero spread. Reprice
entry, risk, target, stop, gaps and final marks in both. Compare ambiguity
bounds and independently check price arithmetic. This tests sensitivity
to the candle assumption. It cannot measure actual transaction costs.

An apparent advantage deserves further research only if its group beats
the rest in hit rate in both years under all assignments, has positive
checked returns under both cost assumptions each year and is positive
in a majority of the eight quarters at 0.05R. Even then these are examined
dates. No new trading policy follows from these diagnostics.

## Results on December 25, 2026

**No group passed.** Each of the 22 groups lost money in each year even
before the extra charge and even allowing the maximum 1.5R payout on
every missing observation. Some groups had higher hit rates in both
years, but no group had more than two profitable quarters across the
two years at 0.05R extra. Keep the existing Agreement comparator.

One 310-case export was available. Cases 61 and 163 still failed the
quote-ordering check. All classifications below use the full population
with bounds on missing outcomes. Monetary figures in R use **checked
observations only**, except where an upper bound is explicitly identified.
All figures are hypothetical replays. There is no evidence of actual
execution fees, financing or slippage in these data.

### Why 2024 was worse

| All EMA opportunities | 2024 | 2025 | Pooled |
|---|---:|---:|---:|
| Checked / eligible | 156 / 157 | 152 / 153 | 308 / 310 |
| Targets / stops / timeout marks | 20 / 135 / 1 | 35 / 115 / 2 | 55 / 250 / 3 |
| Full-pool target rate | 12.7–13.4% | 22.9–23.5% | 17.7–18.4% |
| Median signal ATR14, pips | 3.83 | 5.95 | 4.72 |
| Median first spread, pips | 1.95 | 2.00 | 2.00 |
| Median initial risk, pips | 3.49 | 5.06 | 4.30 |
| Median estimated spread / risk | 50.0% | 34.1% | 39.6% |
| Median observed spread / risk | 54.7% | 39.4% | 45.1% |
| First-quote stops, included in stops | 8 | 1 | 9 |
| Target payouts, R | +30.00 | +52.50 | +82.50 |
| Nominal stop losses, R | −135.00 | −115.00 | −250.00 |
| Additional stop overshoot, R | −5.91 | −3.06 | −8.97 |
| Timeout marks, R | −0.09 | +0.33 | +0.24 |
| Net R before extra charges | −111.01 | −65.23 | −176.23 |
| Net R at 0.05R extra | −118.81 | −72.83 | −191.63 |
| Net R at 0.50 pip extra instead | −133.50 | −80.15 | −213.66 |
| Max drawdown at 0.05R, R | 119.19 | 75.73 | 192.02 |

Spread is included in entry and exit quotes. The observed spread ratios
are medians of individual ratios. The typical spread in pips changed
little, while risk distances were shorter in 2024. Low-ATR setups made up
111 of 157 entries in 2024 and 25 of 153 in 2025.

The checked target rate rose by 10.21 percentage points (20/156 to
35/152). With the three ATR bands held fixed, 5.84 points of that
change were associated with shifts in how common the bands were, and
4.36 points with better hit rates within bands. For estimated spread
burden the corresponding figures were 2.66 and 7.54 points. Rounding
accounts for small differences. ATR enters the initial risk formula,
so these are overlapping descriptions of the same change. This
decomposition cannot identify independent causal effects.

**First-quote check, examined after the group comparison.** In nine
short setups the initial ask was already at or beyond the stop computed
from the bid entry. The exported stop and entry times coincided in all
nine. Together they lost 12.41R before extras, already included above.
One was in expanding Agreement and none in rolling Agreement. This finding
concerns the replay's execution assumptions. The opening ask was unknown
at the signal close. No entry was retrospectively dropped.

### Frozen annual Agreement selections

The two unknowns were skipped by both. Precision, drawdown and returns
therefore have full selection coverage. Recall uses 55–57 possible
targets in the entire pool. Drawdown follows entry order starting at zero.

| Training | Hits / selected | Precision | Full recall | Before extras | Net at 0.05R | Max DD at 0.05R | Net at 0.50 pip |
|---|---:|---:|---:|---:|---:|---:|---:|
| Expanding | 17 / 61 | 27.9% | 29.8–30.9% | −18.50R | −21.55R | 22.34R | −22.13R |
| Rolling 12 months | 14 / 49 | 28.6% | 24.6–25.5% | −12.26R | −14.71R | 15.23R | −16.42R |

Expanding Agreement accumulated 25.50R in hits against 41 nominal stop
losses, with +0.24R of marks, −3.24R of overshoot and −3.05R extra.
Rolling Agreement had 21.00R in hits against 33 nominal stops, +0.33R of
marks, −0.59R of overshoot and −2.45R extra. Both deficits existed before
overshoot or extra costs. Rolling Agreement's +0.52R in 2025 was small
relative to the 15.23R lost in 2024.

### All pre-entry groups

Low and high cutoffs, rounded for display, were 27.29% and 42.11% of
estimated risk for spread, 4.417 and 6.235 pips for ATR, 0.924 and 1.096
for relative ATR, 0.279 and 0.750 M15 ATR for breakout distance and 0.989
and 2.287 hourly ATR for EMA distance. The middle band lies between the
two cuts. Each characteristic separately partitions all 310 signals.
The annual percentages include unknowns in their bounds. R per entry
uses checked entries at 0.05R extra. Positive quarters count only
quarters with at least one checked member.

| Characteristic | Group | Confirmed hits / eligible | Unknown | Hit rate 2024 | Hit rate 2025 | R per entry | Positive quarters |
|---|---|---:|---:|---:|---:|---:|---:|
| Spread / risk | Low | 19 / 75 | 0 | 16.0% | 30.0% | −0.41 | 2 / 8 |
| | Middle | 20 / 94 | 2 | 20.0–22.5% | 22.2–24.1% | −0.53 | 2 / 8 |
| | High | 16 / 141 | 0 | 8.7% | 16.3% | −0.80 | 1 / 7 |
| ATR | Low | 15 / 136 | 1 | 10.8–11.7% | 12.0% | −0.80 | 0 / 7 |
| | Middle | 20 / 94 | 1 | 16.7% | 24.1–25.9% | −0.56 | 1 / 8 |
| | High | 20 / 80 | 0 | 20.0% | 25.7% | −0.39 | 2 / 6 |
| Relative ATR | Low | 12 / 103 | 1 | 8.0–10.0% | 15.1% | −0.79 | 1 / 8 |
| | Middle | 21 / 94 | 0 | 12.2% | 33.3% | −0.50 | 1 / 8 |
| | High | 22 / 113 | 1 | 17.2% | 21.8–23.6% | −0.58 | 0 / 8 |
| Breakout strength | Low | 17 / 110 | 0 | 8.9% | 22.2% | −0.69 | 0 / 8 |
| | Middle | 14 / 102 | 1 | 8.7% | 17.9–19.6% | −0.73 | 0 / 8 |
| | High | 24 / 98 | 1 | 20.0–21.8% | 30.2% | −0.44 | 1 / 8 |
| EMA distance | Low | 17 / 107 | 0 | 11.5% | 20.0% | −0.67 | 0 / 8 |
| | Middle | 17 / 101 | 1 | 8.2% | 25.0–26.9% | −0.66 | 0 / 8 |
| | High | 21 / 102 | 1 | 17.9–19.6% | 23.9% | −0.53 | 0 / 8 |
| H1 trend | Aligned | 45 / 250 | 2 | 11.1–11.9% | 25.0–25.8% | −0.62 | 0 / 8 |
| | Opposed or flat | 10 / 60 | 0 | 19.4% | 13.8% | −0.64 | 0 / 8 |
| Broker time | 08:00–10:45 | 42 / 242 | 2 | 11.8–12.6% | 23.5–24.3% | −0.64 | 0 / 8 |
| | 11:00–13:45 | 11 / 51 | 0 | 20.0% | 23.1% | −0.51 | 0 / 8 |
| | 14:00–16:45 | 2 / 17 | 0 | 0.0% | 16.7% | −0.70 | 1 / 7 |
| Direction | Long | 31 / 164 | 2 | 12.8–14.1% | 24.4–25.6% | −0.59 | 0 / 8 |
| | Short | 24 / 146 | 0 | 12.7% | 20.9% | −0.66 | 0 / 8 |

Stronger breakouts beat the remaining setups by at least 11.2 percentage
points in 2024 and 9.3 in 2025. Low estimated spread burden, middle and
high ATR, high EMA distance and longs also beat their respective complements
in hit rate both years. Trend alignment reversed direction. The latest time
band had only 17 entries. These comparisons overlap, and subgroup sizes
and the small number of years limit generalization.

### Separate test of candle spread sensitivity

| Year | Proxy hits | Zero-spread hits | Proxy gross R | Zero-spread gross R |
|---|---:|---:|---:|---:|
| 2024 | 22–26 | 52–56 | −101.25 to −91.25 | −26.03 to −16.03 |
| 2025 | 36–40 | 54 | −60.77 to −50.77 | −15.46 |
| Pooled | 58–66 | 106–110 | −162.02 to −142.02 | −41.49 to −31.49 |

Zeroing the spread changed risk on 97 entries. The comparison adds
40–52 potential targets across 310 windows, but even the favorable case
lost money in each year. The bounds allow independent orderings of
ambiguous bars, which may not be jointly attainable. Since R was
recomputed, the difference cannot be interpreted as fees paid. The
artificial path is separate from the historical quote bounds.

### Decision and reproducibility

**Next priority.** Before another entry-selection experiment, freeze a
first-quote feasibility check. Log signal time, the first valid bid and
ask, stop distance and the earliest later executable quote separately.
Reprice the comparator at the same decision time. The existing summaries
do not contain the full subsequent quote path for such a change. Keep
the original 310 flags and outcomes untouched. A feasibility check alone
cannot resolve the shortfall in target hits.

Run with the pinned environment and existing private data.

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B loss_diagnostic.py --mt5 --save
.venv/bin/python -B spread_sensitivity.py
.venv/bin/python -B -m unittest -v test_loss_diagnostic test_spread_sensitivity
```

Use `--files` with saved export paths in place of `--mt5` or supply
`--manifest` if multiple earlier batches exist. Each save creates an
ignored `trading-lab/private/loss-diagnostic-*/` directory. The standalone
`report.html` switches between pooled and annual aggregates. Keep the
underlying `observations.csv` and `summary.json` private.
