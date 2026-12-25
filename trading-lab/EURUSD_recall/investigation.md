# EURUSD breakout investigation, 2026-12-25

## Development comparison specified before scoring the new features

The two earlier recovery attempts failed. The next question is whether a small set
of closed-bar features adds information to the existing six logistic predictors.
Use all EMA opportunities for scoring. Keep every Agreement decision. The only
possible additions are RF2 rejects. Do not search for features or cutoffs on the
107 previously reviewed cases.

Use the original XMGlobal-MT5 5 EURUSD audit through **December 2025**. Restrict
the new model comparison to eight successive test quarters from 2024 Q1 to 2025 Q4.
In each fold train on all clear cases since January 2023 up to the beginning of
the preceding quarter. Use that entire preceding quarter for calibration. Purge
both partitions whenever label availability or the end of the full 20-bar window
reaches the next partition. Include all ties at the cutoffs. Keep every scored row,
even skips. These are short-history development fits on previously seen dates.

1. Rebuild Agreement using the original 300-tree RF2 and standardized six-feature
   logistic model. Each score must reach its upper-third cutoff on the calibration
   quarter. Check the RF2 arithmetic sensitivity separately.
2. For a control, use that same logistic score to recover RF2 rejects at or above
   the calibration rejects' top decile, rounded up. For the challenger use the
   same pipeline, target, cohort and cutoff calculation with four features added.
   Both logistic fits use training-only standardization, L2, C = 0.1, and at most
   1,000 iterations. Fit on all clear setups. The positive label is a fixed
   1.5R hit. Stops and timeouts are negative.
3. The first two added features stop **before** the M15 breakout candle. Use
   absolute net movement divided by total absolute movement over 16 close changes,
   and mean true range over four bars divided by the preceding 16-bar mean.
   Also use directional close distance beyond the boundary divided by the signal
   candle range, and directional body divided by range of the last completed
   four-hour broker-clock block. Require H1 and M15 to agree on its four hourly
   candles. The existing six include estimated spread relative to risk. No entry
   spread, entry candle or future extremes enter the model.
4. Report original-hit precision, recall across **all** EMA winners, target counts,
   net R and signal-order maximum drawdown. Use the same fixed exits throughout
   this screen to isolate selection. Use the candle replay with spread, opening
   gaps, timeout marks and 0.05R extra per selection, with 0 and 0.10R sensitivity.
   Show both bounds for ambiguous candles. For ranking, compare a winner with
   each clear nonwinner among rejects in the same scored quarter, giving ties
   half credit. Pool these counts across quarters. No cross-fold score comparisons.
5. Advance only if the augmented combination beats Agreement on both precision
   and full-pool recall even under adverse ambiguity, has at least ten additions,
   and both the additions and union earn positive conservative net R at 0.05R.
   Also require better within-quarter ranking than the six-feature control.
   A failed screen ends this variant without rescoring 2026 or choosing another
   cutoff. Passing only warrants a separate check with validated quotes.

## Reserved forward period

Reserve 1 January through 31 December 2027 by broker entry label, including
the last entries' complete 20-bar windows even if those finish later. No interim
results, early stopping, or reuse for development. This is a data reservation.
Before opening outcomes, lock a qualifying challenger, comparator, cost model
and acceptance criteria. If none qualifies, leave the period unopened. Require
verified bar coverage, an independent signal audit, frozen scores and selections
for every opportunity, and complete bid/ask summaries. Keep unresolved cases
explicit and defer the comparison if coverage is incomplete.

## Decision on 2026-12-25

**Reject the augmented recovery rule.** It added four clear targets and 27 stops.
The 31 additions needed at least 11 hits to beat Agreement's precision of 15/44
and 14 hits to make a positive fixed-exit return with 1R stops and the assumed
cost. The additions lost 21.00R even with zero extra charge.
The rule was never scored on the 2026 cases.

### Quarterly development results, 2024–25

All 310 test entries matched the candle audit for outcome and both return bounds.
There were 58 clear hits and eight ambiguous outcomes, so full recall uses
58–66 possible hits. All eight ambiguous setups were skipped by every rule
below. Net R and drawdown therefore coincide under both orderings. Drawdown
starts from zero and follows the selected signals in entry order.

| Rule | Hits / taken | Precision | Full recall | Net R at 0 | Net R at 0.05 | Net R at 0.10 | Max drawdown R at 0.05 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Agreement | 15 / 44 | 34.1% | 22.7–25.9% | −4.46 | −6.66 | −8.86 | 11.94 |
| Six-feature additions | 2 / 28 | 7.1% | 3.0–3.4% | −23.00 | −24.40 | −25.80 | 24.40 |
| Agreement + six-feature additions | 17 / 72 | 23.6% | 25.8–29.3% | −27.46 | −31.06 | −34.66 | 31.46 |
| Ten-feature additions | 4 / 31 | 12.9% | 6.1–6.9% | −21.00 | −22.55 | −24.10 | 23.35 |
| Agreement + ten-feature additions | 19 / 75 | 25.3% | 28.8–32.8% | −25.46 | −29.21 | −32.96 | 30.81 |

RF2 rejected 199 candidates. Of these, 29 were clear hits, 166 were clear
non-hits and four were ambiguous. Among 603 comparable winner/nonwinner pairs
within the eight quarters, the ten-feature ranking scored 0.541 AUC against
0.509 for six features. These pairs share observations. The difference is
descriptive. Eleven additions came in 2025 Q2 alone and only one hit. The
prior quarter's top decile gives no guarantee of stable coverage or precision.

Agreement itself lost money on these shorter-history quarterly fits at fixed
exits. Keep it as a research comparator. The [annual 2026 quote comparison](coverage-153.md)
uses different dates, model fits and exit assumptions. Its returns should
remain separate. The cost stress test there leaves actual execution costs open.

## RF2 reproduction

The installed macOS arm64 scikit-learn 1.8.0 tree criterion uses a multiply
followed by a fused operation for its weighted Gini comparison. The audit
replays both arithmetic paths from the same training labels, bootstrap counts
and tree seeds. It checks the installed tree features, thresholds and predicted
probabilities and refuses unsupported feature ties. It never fits to archived
probabilities. Those are checked only after prediction.

In 2026 tree **169 of 300** has two tied best root splits on hourly EMA
distance under separate rounding. The first wins a strict comparison. Fusing
the second product with subtraction favors the later split by one floating-point
step. That alone changes all 153 probabilities by up to 0.000710165485.
The fused replay matched the local build exactly. Separate rounding reproduced
all 306 archived 2025 and 2026 evaluation scores exactly, including each year's
upper-third and top-decile calibration cutoffs. The archived build's compiler
settings remain unknown. Both arithmetic paths chose the same annual RF2
entries, calibration groups and quarterly development groups.

The stock local `audit_refit.py` still exits nonzero for score drift. Its
decision, exit and quote scorecards match. In a disposable copy, substituting
only the separate-rounding RF2 scores in `study.score_models` made the strict
checks in `audit_refit.py`, `followthrough.py` and `run.py` pass. Both years'
boolean decisions matched the frozen tables. The largest logistic score
difference was below 4 × 10⁻¹⁶. The original scripts, thresholds, tolerances,
data and results are unchanged.

## Reconstructing the opportunity pool

The bar-only replay used the high and low of 28 M15 bars opening from 01:00
through 07:45. It stopped at the first strict closing break from 08:00 through
16:45, even on days that failed the EMA gate. At the next bar open the last
fully closed H1 must be on the breakout side of its EMA50. Both timeframes
use 500 observed bars to initialize indicators. All broker labels stay unchanged.

From January 2023 through November 2026 there were 985 first breaks, 375 EMA
rejections and 610 accepted entries. Every accepted timestamp, side, boundary,
last input time, ATR14 and both RF2 inputs matched the archive exactly.
Each of the 610 completed four-hour blocks agreed across H1 and M15 for OHLC
and tick volume. There is no native H4 comparison. Twenty observed dates
lacked the reference range, including five with bars during the scan. Another
25 had no breakout. A session calendar is needed to distinguish entire missing
days from closures. The 16:45 scan end comes from the earlier local research
script. No accepted historical trigger was later than 16:00, so the archive
cannot establish that cutoff independently.

**Next step.** Verify the scan end, holidays and missing-session policy, then
capture synchronized bars, signal identities, quote windows and cost evidence
before evaluating fresh outcomes. The six December broker dates in the local
bar exports have no matching audited signals or quote summaries. No new
holdout was evaluated. Avoid further threshold searches on the 107 cases.

## Reproduce from the repository root

Use the pinned Python 3.12 environment. The optional `--save` flag on
`feature_screen.py` stores all 310 decisions, scores, cutoffs and the summary
in a new ignored folder under `trading-lab/private`. The research run was saved
there. The following commands leave frozen outputs intact.

```bash
node trading-lab/report-153.cjs --mt5
cd trading-lab/EURUSD_recall
.venv/bin/python -B reconstruct_signals.py
.venv/bin/python -B rf2_parity.py
.venv/bin/python -B feature_screen.py
.venv/bin/python -B -m unittest discover -p 'test_*.py'
```
