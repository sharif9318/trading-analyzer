# Trading Analyzer · Local edition

This companion runs on your Mac alongside the existing NestJS, PostgreSQL and MT5 setup. It leaves the trading EAs and your recovered source tree untouched. The replay, the decision log reader and the optional brokerage history check have separate jobs.

The GitHub source excludes private market data, generated readers and the packed dashboard. For a separate checkout, restore your private study inputs, results and both readers locally before running `python3 -B trading-lab/build.py` from the Git root. The dashboard checksum in `doctor.py` identifies the original local bundle, so rebuilding with the synthetic examples changes that checksum.

## 1. Open it

Double-click **TradingAnalyzer.html** for offline research and manual CSV import. Use a regular browser with JavaScript enabled. All 46 quote summaries and the prior candle windows are built in.

After installing the workspace, you can open the optional local monitor. Run just the line below in Terminal. It uses Python 3 and its standard library. No pip installation, API key or data migration is required.

```bash
python3 "$HOME/Desktop/trading-analyzer-recovered/trading-lab/monitor.py"
```

Open **Demo monitor** in the browser tab that appears. If the tab does not open, use the local address printed in Terminal. Press Control+C in Terminal to stop. The standalone HTML downloaded separately runs offline. Only the tab opened through monitor.py supports the local data connection.

## 2. Research

- Choose an entry filter. The mint line shows that rule. The dashed line shows the forest using the same exit and cost settings. Each step represents a replay outcome placed at the entry bar label. This is a sequence of signal results, without position sizing, overlapping positions or account constraints.
- Change take profit, stop pricing or extra cost per entry. The initial stop distance is one R. The first screen shows the earlier expanded filter with move-scaled targets, nominal stops and zero extra costs. Switch to **Trigger quote** to include adverse stop overshoots and change **Extra cost / trade** to test sensitivity. Bid/ask spread is already included.
- Inspect the ledger, filter it by direction and kept or skipped signals, and click a row to inspect only the 32 preceding M15 bid candles. The CSV button exports the filtered rows across all pages. Skipped signals have zero contribution. The 1.5R result stays fixed even when you change the exit strategy.
- **Precision** is original 1.5R hits divided by entries kept. **Recall** in the main comparison is the share of the 14 original hits among 46 forest selections. The model score for +0.5R estimates a smaller favorable move. It is a separate selection feature.

### January–November 2026 results

| Filter | Entries | 1.5R hits | Precision | Recall within forest | Fixed 1.5R | Move-scaled | Move-scaled with stop quotes and 0.05R extra cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| Forest | 46 | 14 | 30.4% | 100% | −11.00R | −6.25R | −9.27R |
| Agreement | 11 | 5 | 45.5% | 35.7% | +1.50R | +3.50R | +2.90R |
| Expanded | 29 | 11 | 37.9% | 78.6% | −1.50R | +3.00R | +1.18R |
| Follow-through | 15 | 5 | 33.3% | 35.7% | −2.50R | +0.75R | −0.09R |

The first two return columns assume nominal stops and zero extra costs. The last column is a sensitivity check. A 0.05R cost is illustrative. Costs, slippage, broker fills and financing are unverified.

The new logistic filter used 268 clear examples from 2023–24 and six features available at decision time. The 2025 calibration set its cutoff at 0.35657253 to preserve at least 70% of the original target hits there. That goal failed in the 2026 comparison. The agreement rule also caught five original hits and took four fewer entries. The earlier expanded rule and exit combination were highlighted after reviewing these dates. All estimates are retrospective. No rule has passed a new forward test here.

### Check the skipped signals

The forest retained only 46 of 153 EMA breakouts. Of the other 107, candles indicate 22 clear targets and 3 ambiguous outcomes. The in-app panel **What did the forest miss?** initially shows this candle estimate. For broker quote checks you can optionally run the read-only script below. It requires the connected XMGlobal-MT5 5 demo and EURUSD M15 bid chart. Keep the usual MT5 storage mounted.

1. Copy the script into your Mac’s usual MT5 Scripts directory. This one line preserves any existing file of the same name. If MT5 uses a different data folder, use File → Open Data Folder and copy the file into MQL5/Scripts there.

```bash
cp -nv "$HOME/Desktop/trading-analyzer-recovered/trading-lab/EURUSD_recall/CheckEURUSDSkipped107.mq5" "$HOME/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/MQL5/Scripts/"
```

2. In MetaEditor, refresh Scripts, open CheckEURUSDSkipped107.mq5 and compile with F7. In MT5, use a separate EURUSD M15 chart and run it from Navigator → Scripts. Leave the trading charts and EA settings alone. Watch Experts for progress. The script requests historical quotes. It does not send orders.
3. The default run covers cases 1–107. For a failed or interrupted range, repeat with FirstCase and LastCase set to the desired IDs. Each output is a separate EURUSDSkipped107_*.csv file in MQL5/Files. To open that folder on this Mac, run the line below.

```bash
open "$HOME/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
```

4. In **Research → What did the forest miss?**, select **Import Skipped107 CSV** and choose all the relevant exports together. Repeated identical checked rows count once. A successful retry can resolve an unavailable case. Conflicting checked results stop the import. Missing outcomes widen the recall range. The main 46-case replay stays frozen. Imports disappear on reload.

This new script has been checked against the archived candles and simulated paths. Native MetaEditor compilation and the 107 broker requests remain to be done on the Mac. The exported summaries support consistency checks only. The dashboard does not independently reconstruct the raw ticks.

From the Git root, run `node trading-lab/report-153.cjs --mt5` to check all saved Skipped107 batches in the standard Wine folder without opening MT5. See [the December 25 audit](EURUSD_recall/coverage-153.md) for alternative paths, quote coverage, drawdowns and the RF2 score discrepancy found during refitting.

## 3. Demo monitor

- Read **Gold5ForestEmaDemo** and **EurUsdFadeRf2Demo** decisions only. EURUSD Fade is a different strategy from the breakout replay. The saved example uses six synthetic decisions. It stays separate from current imports.
- Choose the two *_decisions.csv files together for one account. The reader supports the supplied TAKE and SKIP formats. It rejects conflicting decisions for the same instrument and bar. Dates keep the broker's displayed labels. Filenames and order tickets are omitted from the table.
- With monitor.py, the page reads decision logs from the standard Wine MQL5/Files folder and queries only the local Trading Analyzer health and coverage endpoints on port 3001. The default API groups candle coverage by symbol and timeframe across servers. The monitor labels that limitation. Database failure and missing files are reported independently.
- Enable 30-second refresh only when you want updates. It polls while the Demo monitor tab is visible. Manual import pauses automatic refresh. The server binds to 127.0.0.1 on an ephemeral port. There is no public hosting or persistent import store. Close it when finished, particularly on a shared Mac.
- A TAKE records a decision. Check the trade history to verify a fill. A quiet CSV cannot prove whether the EA is scanning. Check MT5 Experts and History for actual execution.

## 4. Developer checks

Run these from the extracted TradingAnalyzer folder. Python 3.12 and Node 22+ are suitable for the tests. The analysis packages are only needed for model reproduction.

```bash
python3 -B build.py
python3 -B test_monitor.py
node --test test-*.cjs
```

For an isolated model run, use Python 3.12 with the pinned research dependencies.

```bash
cd EURUSD_recall
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python verify.py
.venv/bin/python followthrough.py
.venv/bin/python -m unittest test_followthrough
.venv/bin/python build_skipped.py
cd ..
python3 -B build.py
```

The EURUSD_recall directory retains the archived baseline research, including its original notes and its earlier 46-case exporter. Its original README describes the earlier candle comparison. The newer inputs/targets46.csv, results/followthrough.csv, results/followthrough.json and followthrough.md record the quote-checked comparison. The strict checks expect these exact frozen inputs. Use a separate versioned dataset to test later dates.
