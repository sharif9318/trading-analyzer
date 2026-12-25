# EURUSD training-window sensitivity, 2026-12-25

## Protocol specified before the rolling fits

Does removing older training examples improve Agreement on the same EMA
breakouts? Existing expanding results and some annual 2025 decisions have
already been reviewed. This is a development comparison. Do not use the
results to select a 2026 rule or open the reserved 2027 period.

### What changes

Change only the first date eligible for training. Compare each rolling fit
with expanding Agreement at the same refit date. Keep the entire indicator
warm-up for every arm. Expanding starts with the first eligible setup on
February 2, 2021. A rolling fit uses the last 12 or 24 complete calendar
months **before** the separate 12-month calibration period. No shortening
of incomplete windows. At each refit use the following schedule.

| Comparison | Test dates | Training arms | Purpose |
|---|---|---|---|
| Annual | January 2024–December 2025 | Expanding, 12 months | Primary, 310 opportunities |
| Annual | January–December 2025 | Expanding, 12 and 24 months | Matched length comparison, 153 opportunities |
| Quarterly | April 2024–December 2025 | Expanding, 12 and 24 months | Sensitivity to refit timing, seven quarters |

The first complete 24-month fit starts in April 2021 for the April 2024
refit. January 2024 would require January 2021 before warm-up. The single
year and quarterly results overlap the primary sample. Never pool the
three comparisons or treat them as independent replications.

### What stays fixed

- Use the [chronology protocol](chronology.md) and the checked XMGlobal-MT5 5
  EURUSD history. Validate the frozen source files, then truncate inputs
  before January 1, 2026 for reconstruction, features, labels and scoring.
  Include 749 eligible signals through 2025. Keep all scores including skips.
- Retain the two-feature RF2, six-feature logistic regression, training-only
  standardization, original hyperparameters, separate rounding and seed.
  A clear 1.5R target is positive. Stops and timeouts are negative. Exclude
  same-bar ambiguities from fitting. Require both label availability and
  the full 20-bar window strictly before each fit or calibration cutoff.
  Report purges separately from deliberately omitted older history.
- For each model calibrate on the top third of all scores during the prior
  12 months, rounding up and retaining ties. No calibration labels set a
  cutoff. Agreement requires both passes. Show RF2 as a diagnostic only.
- Keep next-bar entry, the fixed 1.5R target, nominal 1R stop, candle
  spread proxy, stop gaps and timeout marks. Report results before extra
  cost, at 0.05R extra per selection and separately at 0.50 pip per
  round trip divided by initial risk in pips. The charges are hypothetical.
  Do not import 2026 quote summaries.

### Decision rule and checks

Screen the 12-month annual policy against expanding Agreement on all 310
opportunities. Require at least 30 selections, strictly higher precision
and full-pool recall for every shared resolution of ambiguous bars,
positive net R in both paid scenarios even at the lower bound, and
worst-case maximum drawdown at 0.05R no greater than the comparator's.
Measure drawdown in signal order from zero without a reset. The other
comparisons assess sensitivity only. No search over additional windows,
cutoffs, features or exits, and no deployment.

Report annual scores, changes among retained, added and removed selections,
and paired differences in percentage points and net R. Resolve each
ambiguous opportunity identically for both models in every scenario.
Check whether net differences survive dropping each test quarter in turn
without refitting. Verify the 2025 annual 12-month decisions against the
frozen 2025 archive and compare all three January 2025 annual fits with
their matching first-quarter fits.

## Results on December 25, 2026

**Keep the existing comparator.** Annual 12-month Agreement passed the
sample, precision and drawdown checks. It failed the recall check and both
cost checks. The quarterly refits also lost the precision advantage.
None of the window lengths warrants promotion. These are historical candle
estimates with the same decision and exit rules in each comparison.

### Annual comparison, 2024–25

There were 58 clear targets and eight ambiguous entries in the 310
opportunities. Both policies selected the same two ambiguous entries.
Ranges allow every ordering of the ambiguous candles. They do not quantify
sampling uncertainty. Drawdown and the main net column include 0.05R per
selection. The last column uses the alternative charge.

| Agreement fit | Hits / selected | Precision | Full recall | Net R before extra | Net R at 0.05R | Max drawdown R | Net R at 0.50 pip |
|---|---:|---:|---:|---:|---:|---:|---:|
| Expanding | 17–19 / 61 | 27.9–31.1% | 26.6–31.7% | −15.36 to −10.36 | −18.41 to −13.41 | 14.94–19.21 | −19.03 to −14.03 |
| Rolling 12 months | 14–16 / 49 | 28.6–32.7% | 21.9–26.7% | −11.66 to −6.66 | −14.11 to −9.11 | 12.70–14.80 | −15.86 to −10.86 |

Across all 256 shared assignments, rolling precision improved by 0.70–1.51
percentage points and recall fell by 4.55–5.17 points. Both policies lost
money even with favorable candle ordering and zero extra cost.

| Change from expanding to rolling | Entries | Clear targets | Ambiguous | Net R at 0.05R for those entries |
|---|---:|---:|---:|---:|
| Retained | 28 | 9 | 2 | −4.56 to +0.44 |
| Removed | 33 | 8 | 0 | −13.85 |
| Added | 21 | 5 | 0 | −9.55 |

The rolling fit avoided 13.85R of losses and added 9.55R of losses for a
net improvement of 4.30R. This difference is independent of ambiguous
ordering. Under the half-pip assumption the improvement was 3.17R.
Removing each quarter in turn from the original 0.05R comparison left an
advantage of 0.10–5.35R. Removing April–June 2025 accounted for the low
end. That quarter alone contributed 4.20R of the 4.30R difference.

The two selection stages moved in different directions. RF2 alone went
from 26 clear targets in 107 selections to 29 in 110. Each had three
ambiguous selections. The logistic requirement then filtered out nine
clear RF2 winners in the expanding fit and 15 in the rolling fit. It also
removed many stops. RF2 alone lost 36.71–44.21R with expanding history
and 33.16–40.66R with 12 months at 0.05R extra. These counts describe
the two fitted pipelines. They cannot isolate a cause for the change.

### Annual results by year

| Test | Fit | Clear training labels | Hits / selected | Precision | Full recall | Net R at 0.05R | Net R at 0.50 pip |
|---|---|---:|---:|---:|---:|---:|---:|
| 2024 | Expanding | 283 | 4–5 / 26 | 15.4–19.2% | 16.0–21.7% | −16.39 to −13.89 | −16.68 to −14.18 |
| 2024 | 12 months | 156 | 5–6 / 26 | 19.2–23.1% | 20.0–26.1% | −14.80 to −12.30 | −16.21 to −13.71 |
| 2025 | Expanding | 427 | 13–14 / 35 | 37.1–40.0% | 33.3–37.8% | −2.02 to +0.48 | −2.35 to +0.15 |
| 2025 | 12 months | 144 | 9–10 / 23 | 39.1–43.5% | 23.1–27.0% | +0.69 to +3.19 | +0.35 to +2.85 |
| 2025 | 24 months | 300 | 11–12 / 35 | 31.4–34.3% | 28.2–32.4% | −8.12 to −5.62 | −8.40 to −5.90 |

On the 157 opportunities in 2024 the shorter fit improved both precision
and recall, but the loss was substantial. On the 153 opportunities in
2025 it earned positive returns in both scenarios at the cost of four
clear winners and 10.0–11.1 percentage points of recall relative to expanding.
Dropping the second quarter reversed its 2025 net advantage to −1.48R.
The 24-month fit lost two clear targets relative to expanding at the same
selection count in the only eligible annual test.

### Quarterly refits, April 2024–December 2025

All three fits saw the same 271 opportunities, 54 clear targets and seven
ambiguous entries. The range of clear training counts reflects seven refits.

| Fit | Clear training labels | Hits / selected | Precision | Full recall | Net R at 0.05R | Max drawdown R | Net R at 0.50 pip |
|---|---:|---:|---:|---:|---:|---:|---:|
| Expanding | 318–542 | 18–19 / 57 | 31.6–33.3% | 30.0–34.5% | −11.59 to −9.09 | 10.09–12.29 | −12.20 to −9.70 |
| 12 months | 137–154 | 12 / 39 | 30.8% | 19.7–22.2% | −8.61 | 12.05 | −9.13 |
| 24 months | 291–300 | 18–19 / 57 | 31.6–33.3% | 30.0–34.5% | −12.81 to −10.31 | 10.71–13.21 | −13.46 to −10.96 |

Quarterly 12-month precision fell by 0.81–2.56 points and recall by
10.0–12.7 points versus quarterly expanding. The 24-month fit changed six
entries each way and matched both classification metrics, with 1.22R less
net return at 0.05R. This comparison uses a different start date from the
annual primary and cannot establish the effect of refit timing alone.

### Verification and next step

No outcome windows crossed the fit or calibration boundaries in the 26
fits. Tests check purging with synthetic overlaps. Two quarterly 12-month
fits had a tree sensitive to rounding. No calibration or test selection
changed. The annual expanding scores reproduced the prior development
ledger. The 12-month model reproduced the 2025 archived RF2 and Agreement
decisions. The annual and quarterly January 2025 checks passed for all
three windows.

The observed improvement depends heavily on one quarter, and 2024 was
weak even before extra charges. Keep the archived Agreement benchmark.
The [logistic filter audit](gate_audit.md) separates the effect of taking
fewer entries from changes in average return and documents the 310-case
bid/ask replay. Verify quote coverage and execution costs before more
model selection. Keep the 2027 forward period reserved.

## Reproduce

Use the pinned environment and the [saved earlier history](earlier_history.md#reproduce).
The optional `--manifest` argument selects a single private batch. No terminal
connection is needed. Omit `--save` for an aggregate report only.

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B training_windows.py --save
.venv/bin/python -B -m unittest -v test_training_windows
```

Each save creates a new ignored `trading-lab/private/training-windows-*/`
directory. It holds the aggregate report in `summary.json`, all calibration
and test scores in `scores.csv`, and matched decisions and candle returns
in `annual_2024.csv`, `annual_2025.csv` and `quarterly.csv`. Keep these local.
