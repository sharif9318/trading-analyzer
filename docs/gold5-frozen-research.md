# Frozen exploratory GOLD research batches

This workflow is for `XM-MT5` / `XMGlobal-MT5 5` / `GOLD`, separate from the registered `GOLD#` study. It makes no trades, changes no database records, produces no profitability metrics and does not change the existing exact-entry guard.

## Freeze a plan

`gold5-research-plan.cjs create ABSOLUTE_PLAN.json` reads the latest 10,000 M15 candles in a single read-only database transaction. It calculates every candidate using the established exploratory rule geometry, orders candidates newest first and stores the validated candle snapshot, candidates, model-file hashes and a payload checksum in a new mode-0600 JSON file. Exclusive creation refuses to overwrite an existing plan. The snapshot contains market candles and derived timestamps, not database credentials or account identifiers. A failed write can leave an incomplete file; checksum validation will reject it. Preserve the file if you want to reproduce later batches.

Each candidate is retained even if fewer than 20 consecutive 15-minute candle labels are present after its entry. Such entries are marked `missing-or-noncontiguous-horizon-bars`; they are not silently counted as wins or losses. The strict contiguous-bar collector cannot capture those cases as currently modeled, including some legitimate market closures. A future implementation would need an explicit closure-aware horizon policy.

`batch PLAN.json INDEX` prints up to five eligible candidate labels for the selected zero-based batch, independent of trade outcomes. The returned `candidateBarsCsv` can be pasted into the batch collector. A plan is tied to its stored snapshot, not the changing latest database window. Capture eligibility uses candle labels only; it does not establish provider tick availability.

## Capture a bounded batch

Compile `mt5/ResearchRawQuoteHorizonBatch.mq5` in MetaEditor after copying it to the terminal's `MQL5/Scripts` directory. Use only a connected `XMGlobal-MT5 5` demo account. Paste the planned comma-separated seconds into `CandidateBars`. Every input is validated before the first history request, and each candidate is captured twice using the existing 20-bar JSON format. At most five labels are allowed per run. Each capture limits each 15-minute chunk to 25,000 returned quotes and the full window to 250,000; errors, missing bars, bad ordering, timeouts and short writes stop the batch. Earlier completed files remain available; a failure can leave a `.partial` file. There are no order, backend, or database calls.

`MaxAgeDays` defaults to **7** and cannot exceed 180. Raising it requests older broker history. MT5 can synchronize tick history from the oldest requested date to the present in its own disk cache; the returned JSON limits do not limit that cache or the provider's synchronization work. Check available space and where the terminal stores its cache before raising the age. Merely connecting another SSD does not relocate the existing Wine/MT5 data directory. See the official MQL5 tick-history documentation: https://www.mql5.com/en/book/applications/timeseries/timeseries_ticks_mqltick

Different completed files and matching overlapping quotes do not prove separate provider data, complete history or executable fills. The script stops at the first failed request rather than automatically retrying or silently skipping it.

## Replay a frozen batch

`replay PLAN.json ABSOLUTE_MT5_ROOT INDEX` reads the frozen candles, validates the plan checksum, rechecks candidate selection and verifies that the research model files and rules still match their recorded hashes. It scans completed captures as the multi-candidate tool does; missing, rejected and unresolved cases remain explicit. It assumes the signal is observed on the first returned entry-bar quote, a one-second entry delay, and zero extra delay for a stop/target trigger. A 20-bar timeout exit, real fills, slippage, fees and financing are not modeled. No strategy-level performance is inferred. Raw timestamps remain broker labels, not verified UTC times.

```sh
node scripts/gold5-research-plan.cjs create /absolute/path/plan.json
node scripts/gold5-research-plan.cjs batch /absolute/path/plan.json 0
node scripts/gold5-research-plan.cjs replay /absolute/path/plan.json /absolute/path/to/mt5-root 0
node --test test/gold5-research-plan.test.js
node scripts/verify-raw-quote-batch.cjs
```

The collector test compiles translated MQL control flow using mocked APIs; it does not replace compilation in MetaEditor or validate broker history. Snapshot and model hashes detect accidental changes but are not cryptographic proof that captured files came from a broker.
