# Expanded EURUSD annual evaluation, 2026-12-25

## Protocol fixed before generating earlier outcomes

The purpose is to establish a reproducible chronological benchmark. Keep the
existing RF2 and Agreement models and test the effect of expanding the available
training history. Do not search for better cutoffs or refit the rejected recovery
and retest rules. No change to the operating EAs.

### Data and timing

- Verify the private batch, the frozen source hashes and the full November 2022
  overlap. Use earlier bars before November 1 and the original series from then
  through November 30, 2026. Join only in memory. No forward filling. The earlier
  warm-up now supports 24 additional signals in November–December 2022. These
  provide a complete calendar year for the first calibration.
- Start on February 2, 2021 after both 500-bar warm-ups. Use the reconstructed
  first strict break on M15, the completed H1 EMA50 at decision time, and the
  original six pre-entry features. Require agreement with all 610 archived
  signal identities, sides, boundaries, indicator inputs and candle replays.
  Keep raw broker labels. An observed shortened holiday bar counts as one
  observation for subsequent indicators. No fabricated holiday bars. Require
  20 complete tradable M15 bars for every outcome, including skipped signals.
- Enter at the next M15 open with the existing estimated bid/ask convention.
  Use the original 1.5R target and 1R stop throughout. Require independent
  price-level verification. A target is positive, stops and marked timeouts
  are negatives. Exclude ambiguous same-bar labels from fitting and retain
  them in the evaluation bounds. Never mix historical candles and checked
  quotes into one performance path.

### Annual walk-forward splits

| Fit on expanding history | Calibrate | Evaluate |
|---|---|---|
| February–December 2021 | 2022 | 2023 |
| February 2021–2022 | 2023 | 2024 |
| February 2021–2023 | 2024 | 2025 |
| February 2021–2024 | 2025 | January–November 2026 |

Require both the full 20-bar horizon and label availability strictly before
the next split boundary. Do not train on calibration outcomes. Fit RF2 on
breakout and hourly EMA distances using the separate-rounding replay, 300
trees, depth two, minimum eight observations per leaf, one feature per split
and seed 42. Fit the six-feature logistic model with training-only standardization,
L2 penalty, C = 0.1 and at most 1,000 iterations. Freeze each score's upper
third cutoff on all calibration candidates, rounding up and including ties.
Agreement requires both passes. Retain both scores and cutoffs for all test
entries. Check the sensitivity of decisions to fused arithmetic.

### Scorecards and interpretation

Report sample size, precision, full-pool recall, fixed net R and maximum
drawdown from zero in signal order. Use 0.05R extra per selected entry.
Also show zero extra and a replacement charge of 0.50 pip per round trip
divided by each initial risk in pips. Keep spread and stop gaps or quote
overshoots in the base replay. These extra costs are assumptions.

Report annual candle bounds and a chronological pooled development scorecard
for 2023–25. Compare the expanded Agreement with the original Agreement on all
153 matched 2026 quote summaries only after freezing predictions. Require
strictly higher precision and full recall and positive net R at both paid
costs to pass this descriptive check. Also show RF2. No tuning, promotion
or live deployment follows from these previously reviewed evaluation dates.
January–December 2027 remains an unopened forward period, including the
last entries' full outcome windows. Lock any future challenger separately.

## Results on December 25, 2026

**Keep archived Agreement as the comparator.** Training on the longer
history reduced both precision and recall on the checked 2026 sample. It
lost money in both extra-cost scenarios. The experiment changes the training
period while keeping the feature definitions, model settings, calibration
rule and fixed exits constant. The older policy called “Expanded” is a
different selection rule.

### Calendar and populations

All three [2021 exceptions](earlier_history.md#calendar-review) matched
XM's schedules and both observed bar grids. All 14 affected EMA candidates
had complete windows. No bars were filled or removed to make the checks pass.
The 268 setups through October 2022, 24 newly usable November–December
setups and 610 archived setups gave **902 unique opportunities**. The
six model inputs matched the original series exactly for all 610. Independent
price calculations verified all 902 fixed-target candle outcomes. The
16:45 scan cutoff remains [inferred](reconstruct_signals.py).

For November 2022 onward the validator pins both observed time grids on
16 exceptional weekdays, with seven closures, five late opens and four
early closes. [XM’s 2022–23 schedule](https://www.xm.com/assets/pdf/new/holiday_schedule/2022/XM_Stocks/EN_XM-holiday-trading-hours-2022.pdf)
shows the December 26 closure and January 2 start at 09:00 GMT+2. Notices
from XMTrading Labo for [2023–24](https://fxplus.xmtrading.com/news/n2023122201.html),
[2024–25](https://fxplus.xmtrading.com/news/n2024122301.html) and
[2025–26](https://fxplus.xmtrading.com/news/n2025122201.html) corroborate the
later holiday patterns. These are secondary sources in Japan time, and
the 2024 notice has inconsistent year labels. For these years the check
establishes archive consistency only. On December 24 and 31, 2024 the
archive includes a bar labelled 20:00 in both series. Retain these observed
bars for later indicators, but require outcome windows to end by 20:00.
No replay uses either boundary bar. Apply no global time shift.

### Training and evaluation counts

| Evaluation year | Clear fit labels | Fit targets | Ambiguous excluded | Calibration | Test | Purged at boundaries |
|---|---:|---:|---:|---:|---:|---:|
| 2023 | 127 | 26 | 6 | 159 | 147 | 0 |
| 2024 | 283 | 71 | 9 | 147 | 157 | 0 |
| 2025 | 427 | 96 | 12 | 157 | 153 | 0 |
| 2026 through November | 580 | 118 | 16 | 153 | 153 | 0 |

The 610 test decisions each occur once. The 616 calibration records
include dates that become training data in later folds. Neither arithmetic
path changed a selection in these folds. A separate direct 2026 fit
reproduced both models' scores to the tested precision.

### Agreement on candles

Ranges reflect unknown ordering when both prices occur within one bar.
Precision and recall bounds allow ambiguous entries on both sides of the
selection. Recall counts all eligible target hits. Net and maximum drawdown
include 0.05R extra per selection. The pooled row follows signal order
across the three development years without resetting drawdown in January.

| Period | Pool | Clear targets + ambiguous in pool | Hits / selected | Precision | Recall | Net R | Max drawdown R |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2023 | 147 | 25 + 3 | 4–5 / 30 | 13.3–16.7% | 14.8–19.2% | −21.50 to −19.00 | 20.45–22.95 |
| 2024 | 157 | 22 + 4 | 4–5 / 26 | 15.4–19.2% | 16.0–21.7% | −16.39 to −13.89 | 14.69–16.79 |
| 2025 | 153 | 36 + 4 | 13–14 / 35 | 37.1–40.0% | 33.3–37.8% | −2.02 to +0.48 | 4.50–7.00 |
| 2023–25 | 457 | 83 + 11 | 21–24 / 91 | 23.1–26.4% | 23.1–27.9% | −39.91 to −32.41 | 34.99–41.76 |
| Jan–Nov 2026 | 153 | 36 + 3 | 2 / 12 | 16.7% | 5.1–5.6% | −7.60 | 9.05 |

RF2 alone selected 170 of the 457 development candidates. Its 42–47 hits
gave 24.7–27.6% precision, 47.2–53.4% recall and −70.36 to −57.86R net.
Even under favorable ordering both rules lost money over 2023–25.

### Matched January–November 2026 quotes

All 46 original and 107 skipped broker summaries passed the identity checks.
The denominator for recall is 36 targets across 153 opportunities. Each row
uses the original 1.5R target, quoted spread and observed stop overshoot.
The two extra charges are alternatives. Drawdown uses the 0.05R scenario.

| Rule | Hits / selected | Precision | Recall | Net R before extra | Net R at 0.05R | Max drawdown R | Net R at 0.50 pip |
|---|---:|---:|---:|---:|---:|---:|---:|
| Archived RF2 | 14 / 46 | 30.4% | 38.9% | −11.72 | −14.02 | 21.77 | −17.91 |
| Longer-history RF2 | 13 / 49 | 26.5% | 36.1% | −16.92 | −19.37 | 19.73 | −22.45 |
| Archived Agreement | 5 / 11 | 45.5% | 13.9% | +1.45 | +0.90 | 3.85 | +0.55 |
| Longer-history Agreement | 2 / 12 | 16.7% | 5.6% | −7.08 | −7.68 | 9.13 | −7.86 |

Longer-history Agreement retained four entries with zero targets, dropped
seven including all five previous targets and added eight with two targets.
It failed all four criteria. The archived +0.90R uses fixed exits. The
earlier +2.90R estimate used move-scaled exits. These are retrospective
quote replays with small selections. Actual fills, commissions and slippage
remain unverified.

**Follow-up.** The [training-window comparison](training_windows.md) used
the same opportunities, decision time and costs on development dates.
Verify the scan boundary and obtain execution-cost evidence before locking
a forward comparison. Leave 2027 untouched.

## Reproduce locally

Use the pinned study environment and the [saved private batch](earlier_history.md#reproduce).
The first evaluation uses candles alone. The second also reads existing
local quote summaries and writes a new ignored run folder.

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B chronology.py
.venv/bin/python -B chronology.py --mt5 --save
.venv/bin/python -B verify.py
.venv/bin/python -B -m unittest discover
```

Use `--manifest` to select the saved manifest if multiple batches exist.
Use `--quotes` with one or more Skipped107 CSV paths in place of `--mt5`
when reading from another local folder. Neither option launches MT5.
Each `--save` creates `trading-lab/private/chronology-*/` with
`calendar-review.csv`, `scores.csv` including skips, `test-candles.csv`,
`summary.json` and, when requested, `test-quotes.csv`. Keep these files private.
