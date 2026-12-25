# Half-R follow-through experiment

This is a retrospective comparison on dates already used to study other models. The new rule below was written before running its scores. Its design may reflect what earlier analyses found. A future evaluation needs unseen dates.

1. Keep the EURUSD breakout candidates, original two-feature forest (RF2), agreement and expanded rules unchanged. The new model can only remove RF2 selections.
2. Fit an L2 logistic regression (C = 0.1, standardize on training rows) to all earlier EMA entries with a clear answer to a new question. Did the price reach +0.50R before hitting the initial stop within 20 bars? Use the six existing closed-bar features in study.FEATURES. Exclude ambiguous high/low ordering for this label. A timeout below +0.50R is a negative if even the upper bound is below +0.50R.
3. Fit on 2023–24 and calibrate on 2025 before applying the rule to January–November 2026. Use the earlier split, training 2023 and calibrating 2024, as a candle-only check for 2025. Purge full 20-bar windows reaching the next year from both fit and calibration. Scores use only inputs available before entry. No quotes from the evaluation set enter fitting or calibration.
4. On the calibration year's forest picks, try retaining the top 50%, 60%, 70%, 80%, 90% and all by follow-through score. Keep tied scores together. Require at least 70% recall of the original 1.50R winners under conservative candle ordering. Pick the highest lower-bound precision, breaking ties in favor of higher lower-bound recall and then more coverage. The all-trades cutoff is zero. Lock this numeric cutoff before scoring the evaluation year. The recall constraint is a calibration objective, never a guarantee on later data.
5. For entries kept, use the existing move-scaled target from targets.predict. Its regressor forecasts capped favorable movement using prior candles. Reference its predictions to the previous year's median, scale 1.50R proportionally and round to the nearest 0.25R in 0.75–2.50R. Compare to a fixed 1.50R on identical entries. The selection label always remains the 1.50R hit.
6. Compare all four rules on the original 46 matched 2026 MT5 summaries. Precision is original hits per retained entry. Recall uses all 14 original hits among the 46. Quote totals pay nominal target, nominal −1R stop or final quote mark, with an illustrative 0.05R extra cost shown separately. The same nominal barrier rule may understate stop overshoot. A separate sensitivity calculation uses the recorded stop quote for losses. One R is each entry's initial stop distance. These are hypothetical results before actual slippage, fees, financing, position sizing and account constraints.
7. For wider context, report M15 candle outcome bounds on all EMA candidates, including those skipped by the forest. These comparisons have a different recall denominator. High/low ordering within a bar is unknown, historical spread is an estimate and MT5 quotes are available only for the forest subset. Quote matches do not establish complete history.

Run with Python 3.12 and the versions in requirements.txt. Execute python3 followthrough.py with an optional path to the MT5 target CSV. By default that file is inputs/targets46.csv. Results go to results/followthrough.csv and results/followthrough.json. Existing baseline outputs remain intact.

## Results after applying the locked rule

Of 304 training paths, 85 clearly reached half R, 183 clearly did not and 36 were ambiguous. On 51 calibration-year RF2 picks, a cutoff of 0.3565725301770676 kept 31. The lower bound of recall for the original target was 76.5%. On 46 subsequent picks, that cutoff kept just 15. Only six of them reached half R and five reached 1.50R.

| 2026 selection | Entries | Hits at 1.50R | Precision | Recall of 14 | Fixed | Scaled | Scaled less 0.05R each |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RF2 | 46 | 14 | 30.4% | 100.0% | −11.00R | −6.25R | −8.55R |
| Agreement | 11 | 5 | 45.5% | 35.7% | +1.50R | +3.50R | +2.95R |
| Expanded | 29 | 11 | 37.9% | 78.6% | −1.50R | +3.00R | +1.55R |
| Half-R screen | 15 | 5 | 33.3% | 35.7% | −2.50R | +0.75R | 0.00R |

The screen skipped 22 stops and nine of the 14 original winners. It missed the recall goal. The scaled targets increased the payoff on the same five hits. Applying observed stop quotes and the illustrative extra cost together reduces the screen's total to −0.09R. In the earlier 2025 check, calibration on 2024 kept all RF2 selections. That year offers no evidence of added screening value. With all 153 EMA signals as context, the 2026 screen caught five of 36–39 possible candle targets. Those bounds imply 12.8–13.9% recall over the wider pool.

Reproduce the checks with `python3 -m unittest -v test_followthrough`. They cover ambiguous labels and score ties, verify the cutoff is insensitive to changes to later data, check feature inputs and validate the 46-case ledger.
