# EURUSD Agreement decision record · December 25, 2026

**Decision — paper observation only.** The move-scaled replay earned
+3.23R after an extra 0.50 pip per selection. Without its best month it
lost 0.62R. The fixed exit lost 2.13R under the same check. Neither
passed the concentration test. These are retrospective quote simulations.

## Run the demo observer

1. On **XMGlobal-MT5 5 demo**, open a new EURUSD M15 bid chart without an EA.
   In Navigator, refresh **Indicators** and attach **EurUsdAgreementPaper**.
   The source and binary are already installed. No script runs or exports
   are needed. Leave Algo Trading, accounts and existing charts unchanged.
2. Look for the **PAPER ONLY** panel. It starts with the next new bar.
   The daily range uses 01:00–07:45 M15 candles. The first strict closing
   break in the 08:00–16:45 scan with a matching completed hourly EMA50
   direction is eligible. A first break against the EMA ends the day.
   The last scan label is inferred from the earlier research. All times
   are raw broker labels. Decisions occur at 08:15–17:00.
3. Leave MT5 connected and awake. A **Paper long** or **Paper short** is a
   hypothetical observation. A **Skipped** observation tracks a missed
   opportunity. The reference levels stay fixed during the five-hour
   window. They do not show an open position. The panel only updates
   the outcome after it can verify all 20 bars, even after an early exit.
4. The tally covers this attachment only. **Picks** counts checked
   Agreement entries. **1.5R hits** counts their original targets.
   **Missed** counts targets on checked skips. **Unknown** includes
   incomplete scans or interrupted windows. The session totals use an
   illustrative 0.50 pip extra. Individual results also show the separate
   0.05R scenario. Keep each private `MQL5/Files/EURUSDAgreementPaper_*.csv`
   for reconciliation after restarts. No file is sent anywhere.

The indicator refuses real accounts, the wrong symbol or server and a
chart with an EA. It has no order functions. If an earlier session was
missed or the terminal was closed, there is no backdated trade. A quiet
chart cannot prove complete coverage. The 2026 model selected just eleven
entries in eleven months.

## Decision specified before combining the two quote ledgers

Use only the **original** archived Agreement procedure from [design.md](design.md).
It has two chronological checks with the same 2023 training start, an expanding
fit, a separate prior year for calibration and different fitted weights.
The 2025 check fits 2023 and calibrates on 2024. January–November 2026 fits
2023–24 and calibrates on 2025. These dates have been examined. The later,
longer-history comparisons in [feasibility.md](feasibility.md) answer a
different question. Do not substitute their flags, try other cutoffs, search
subgroups, move stops or fit a new strategy.

Lock the original first-quote entries and both existing exits. Use 1.5R as
the primary exit and target label. Show the already published move-scaled
exit separately on identical selections. Count hits and full-pool recall
against 1.5R for both. Match all original decisions by time and side to
Development310 for 2025 and Targets46 plus Skipped107 for 2026. Preserve
failed rows as unknowns. Do not compute a trading result if a selected
quote is missing. Count the earlier and later scores only once.

Pay quoted stop overshoot, cap gains at the selected target, and include
final marks. Deduct 0.05R per entry or alternatively 0.50 or 1.00 pip per
round trip, divided by the actual initial risk in pips. Spread is already
embedded. Compare with zero for staying flat. Show net R and drawdown in
signal order, each year's result, and the remaining return after removing
the largest individual gain or best calendar month, without refitting.
Include months without a selection. These deletions measure concentration.
They are not actionable exclusions or statistical confidence limits.

Require positive pooled and annual results at both 0.05R and 0.50 pip
and positive pooled returns after either deletion at each of those costs
before calling an exit robust to these checks. The one-pip case is an
extra stress. Even passing would only support prospective observation.
Both archives have influenced research, the scaled exit was developed
after inspecting results and actual execution costs are unknown. Keep
real-money trading off. No new entries can increase recall by changing
the exit alone.

## Prospective observation plan

Freeze the 2026 Agreement classifier, prior-year cutoffs and move forecast
without any retraining. Measure all EMA candidates, including rejections.
Log the decision on a newly observed bar before pricing a paper position.
Observe the first strictly later live quote following the recorded decision
within 30 seconds of bar open. Keep the original 20-bar deadline. Compare
both exits on the same subsequent quote. A spread covering the opening
stop distance is recorded as a diagnostic. Do not change the frozen mask.
Unknown or incomplete quotes stay unknown. The historical first-quote
totals cannot be attributed to this later timing.

Use December 2026 only to commission the observer. Reserve January through
December 2027 as the forward period. No holdout data used in development,
no tuning during observation and no automated promotion. Reconcile logged
coverage against an independent complete bar history before interpreting
forward recall. A paper observation cannot verify a fill or live fees.

## Matched results · December 25, 2026

Of 306 opportunities, 305 had checked quotes. The only unresolved case
in these two periods was a 2025 skip. All 34 selected entries were
priced. Counts use the original targets even when the payout changes.
One R is the initial distance from the entry reference to the stop.

| Archive | Hits / selected | Precision | Recall of all eligible hits | Fixed net at 0.50 pip | Scaled net at 0.50 pip |
|---|---:|---:|---:|---:|---:|
| 2025 | 9 / 23 | 39.1% | 25.0–25.7% | +0.18R | +0.69R |
| Jan–Nov 2026 | 5 / 11 | 45.5% | 13.9% | +0.55R | +2.55R |
| Pooled | 14 / 34 | 41.2% | 19.4–19.7% | +0.72R | +3.23R |

| 34 identical selections | Fixed 1.5R | Move-scaled |
|---|---:|---:|
| Before extra charges | +3.11R | +5.62R |
| Net at 0.05R extra | +1.41R | +3.92R |
| Net at 0.50 pip extra instead | +0.72R | +3.23R |
| Drawdown at 0.50 pip | 5.66R | 5.36R |
| After dropping the best individual net gain at 0.50 pip | −0.77R | +0.81R |
| After dropping the best calendar month at 0.50 pip | −2.13R | −0.62R |
| After dropping the best calendar month at 0.05R | −1.49R | +0.02R |
| Net at 1 pip extra instead | −1.66R | +0.84R |
| Pooled break-even extra round-trip cost | 0.652 pip | 1.177 pips |

At half a pip the scaled exit added 2.51R to the fixed exit on the same
34 entries. Ten of 23 calendar months were positive and five had no
entries. The best month contributed 3.85R against the full 3.23R total.
An exit change cannot recover any of the 57–58 missed winners. Further,
the 2025 scaled return turns negative at one pip (−0.80R). A pooled
break-even cost is a sensitivity calculation, not a broker price.

The earlier −14.80R and −18.26R figures in [feasibility.md](feasibility.md)
still stand. They cover **2024–25**, different training histories and a
later entry, with a different extra charge. The archived 2025 decisions
here coincide with the 2025 rolling 12-month decisions. The 2026 fit adds
2024 to training and uses 2025 for calibration. Do not interpret this
as an improvement from changing the window or a two-year test of the
single frozen 2026 model. The favorable subset has been inspected many
times. The next evidence should come from recording decisions before
their outcomes and reconciling actual costs independently.

## Verification

The model builder checks the separate-rounding 300-tree forest, six-input
logistic model and the 300-tree move regressor against the frozen archive.
The move forecast uses 14 inputs. The nearest quarter-R target is frozen
at the decision and bounded from 0.75R to 2.50R. All models use closed
bars. Price uses ask for long entry and bid for short entry. The stop
distance is the larger of 0.75 M15 ATR and directional distance to the
range boundary. Quotes at the paper entry can immediately hit the stop.

The generated calculation code was compiled in a C++ harness against
the pinned 2026 bars. It matched all 153 eligible decisions and scaled
targets, rejected 79 first breaks at the EMA and refused the scan slots
on a day without a reference range. A synthetic provider exercised the
decision write before the later price, missing data, disconnects, wrong
context, tied times, immediate stop, partial responses, adverse overshoot
and post-exit verification. Isolated MetaEditor compilation reported
zero errors and warnings. An attached chart, native callback timing,
broker history availability and actual execution remain unverified.

The [MetaQuotes tick documentation](https://www.mql5.com/en/docs/series/copyticksrange)
describes partial history on synchronization errors. The observer checks
provider errors as well as tick counts, time order and the 20 complete
bid candles. These checks cannot prove every ask tick is present.
The [CFTC forex advisory](https://www.cftc.gov/LearnAndProtect/AdvisoriesAndArticles/CustomerAdvisory_MustKnowForex.html)
explains dealer pricing, expenses and margin risks.

From the study directory with the original files available, the evidence
command reads existing exports. The builder writes to a new ignored
private directory. It never installs or starts anything.

```bash
.venv/bin/python -B agreement_evidence.py
.venv/bin/python -B -m unittest -v test_agreement
.venv/bin/python -B build_agreement.py
```
