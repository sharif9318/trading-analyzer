# EURUSD breakout, entry selection and variable exits

**The model changed how much the winners paid. It identified the same 14 winners and the same 32 losses.** None of the entry rules tested with thresholds chosen from earlier years beat both the strict filter's precision and its recall on these 46 cases. The results are historical and exploratory. No order was placed.

## What changed from January to November 2026

The base model is the two-feature forest for the EURUSD EMA breakout on XMGlobal-MT5 5. EURUSD Fade and GOLD have separate rules. The table uses the same entries, same initial stop and same 20-bar horizon across each row. One R is the original entry-to-stop distance.

| Entry selection | Trades | Original target hits | Precision | Recall within the 14 | Fixed 1.5R | Move-scaled | Fixed 2.25R |
|---|---:|---:|---:|---:|---:|---:|---:|
| Forest | 46 | 14 | 30.4% | 100% | −11.00R | −6.25R | −3.75R |
| Both models agree | 11 | 5 | 45.5% | 35.7% | +1.50R | +3.50R | +5.25R |
| Agreement or especially strong forest score | 29 | 11 | 37.9% | 78.6% | −1.50R | +3.00R | +3.50R |
| Rule selected on 2025 for the 60% recall goal | 23 | 7 | 30.4% | 50.0% | −5.50R | −2.25R | −0.25R |

Precision and recall in this table always refer to the original 1.5R outcome. The 1.5R outcomes matched all 46 historical broker quote summaries. The other exits are estimates from M15 candles. The 2.25R column illustrates a strong historical benchmark identified after reviewing the grid. The stronger forest exception and its combination with variable targets were highlighted after inspecting the comparisons. The calibration year's best fixed level on forest picks was 2.5R. It produced −4R on the next 46. None of these comparisons used new market dates.

## What the tests mean

- Both models agree when the two-feature forest and the six-feature logistic regression each exceed or equal their previous-year upper-third cutoff. The expanded selection keeps those cases and adds original forest picks that reach the previous year's top-decile forest threshold. On 2026 dates, this adds six target hits and twelve stops. Their combination with the move-scaled exit is a secondary comparison. After a hypothetical additional cost of 0.05R per trade it would have +1.55R across the 29. That cost is illustrative.
- The 60% recall goal was an assumed research preference. Keeping nine wins would require at most ten stops to improve on 5/11. Relaxing the old logistic cutoff captures the ninth win on the 29th pick. There was a small hindsight improvement with just one more winner at 6/12. A separate hindsight ranking using the context forest gave 8/16. The cutoff set from the previous year's forest selections gave 3/8. The hindsight rankings require scores from the entire evaluation year.
- The 14-win denominator is specific to the original forest. Of 153 broader EMA opportunities, 36 were clear candle-based targets and 3 were ambiguous. The forest excluded 22 clear potential targets before the second model. There is no broker summary here for those 107 other entries.
- A separate Random Forest regressor estimates how far price may move in the trade direction before the stop or deadline. It uses earlier closed bars. The regression's training label uses the lower bound of the maximum favorable excursion, capped at 4R. The target scales 1.5R by the prediction relative to the prior year's median forecast. It is rounded to a quarter R between 0.75 and 2.50. The 46 actual assignments ranged from 1.25R to 2.50R. This is a relative sizing heuristic. The forecast itself is not the take-profit.
- With 20,000 random permutations, moving the same target sizes among the 11 agreement trades gave a theoretical average of +3.45R, very close to the model's +3.50R. For the 29 expanded trades the average was +1.00R under stop-first scoring. About 17% of shuffles matched or beat +3R. The earlier 2025 expanded sample had 26 signals and a move-scaled result between −0.59R and +2.16R. There is little evidence so far that the model can consistently match a better target to a particular entry.
- The time split used 2023–24 for fitting and 2025 for calibration before scoring 2026. The earlier check used 2023 to fit and 2024 for calibration before scoring 2025. Yearly refits make the 2025 evaluation different from the calibration scores used for 2026. Classifiers excluded ambiguous training labels. The regressors used all 304 training paths with conservative bounds. Broker times are display labels.
- Candles model bid and estimate ask using each bar's reported spread. Entry uses the first bar open. Exit uses bid for longs and ask for shorts. A candle touching both levels gives lower and upper scenarios unless its open determines the first event. A timeout uses the last exit-side close, adverse gaps can exceed one R, and gains are capped at the target. Entry-quote sensitivity replaces only the opening quote and initial risk. No extra commissions, financing, actual slippage, fills, position sizing or account constraints are assumed in the headline totals.

## Optional quote verification on the Mac

The included CheckEURUSDTargets46.mq5 is a read-only historical script. It has no trading functions, DLLs, external endpoints or EA settings. It checks only the same 46 dates and targets. Its calculation was exercised on simulated quotes in C++ here. Actual MetaEditor compilation and broker replay are pending.

1. Put the file in the active MT5 data folder under MQL5/Scripts. Open it in MetaEditor and compile with F7.
2. On the connected XMGlobal-MT5 5 demo, open a separate EURUSD M15 bid chart. Run the script once from Navigator with FirstCase 1 and LastCase 46. Leave the trading EAs alone. Watch Toolbox → Experts.
3. The script writes EURUSDTargets46_*.csv under MQL5/Files. It stores the maximum favorable quote before the stop, stop time, last mark and original trigger identity. It validates all 20 bars even after a stop. The early 1.5R exit never prevents checking farther targets. A failed or partial case remains unpriced.
4. With the extracted project folder in Downloads, run the following optional summary. It uses standard Python only. If several exports exist, append the quoted path to one complete CSV.

```bash
python3 "$HOME/Downloads/EURUSD_recall/check_quotes.py"
```

This summary checks the new run against the original quote identities. It uses nominal target/stop values and final quote marks. Even identical broker responses do not establish that the quote history is complete.

## Files and reproducibility

- results/cases_46.csv contains a row per verified entry. The move_scaled_tp_R field is the assigned target. The move_scaled_tp_pips_at_quote column converts it to a distance using the initial broker quote. New outcomes still use the candle simulation.
- results/filters.csv covers signal selection. RF2 recall uses forest winners. The all_EMA_recall columns use all EMA winners. Each low/high pair is a range for ambiguous barrier ordering. Rates are fractions.
- results/exits.csv compares every target on each group. The bar_proxy rows are the main comparison. The entry_quote_then_bar_proxy rows are a sensitivity check. Times, forecast details and full decisions are included in all_2025.csv and all_2026.csv.
- The design documents record stages of this exploratory study. policies.json and calibration.csv record choices. The hindsight curve is descriptive only. Randomization and monthly resampling keep models and decisions fixed, so they do not quantify the uncertainty of choosing among many models.
- Inputs are the archived XM M15 and H1 bars, previously generated signals and scores, and the uploaded 46-case MT5 summary. No live account or network connection is needed to reproduce the historical calculations.

Run these commands in the extracted folder using Python 3.12. Only installing the dependencies requires a network connection. The scripts assert that source files are unchanged. The MT5 script is frozen to the included set of decisions.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
.venv/bin/python verify.py
```
