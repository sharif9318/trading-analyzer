# Exploratory selected-candidate GOLD replay

This tool applies the single-candidate quote replay to one to five explicitly selected raw M15 bar labels. Choose the list before inspecting outcomes and retain missing or rejected cases. It is exploratory `GOLD` / `XMGlobal-MT5 5` research, not the preregistered `GOLD#` study, a live order system, or a profitability report.

For each selected bar, it looks recursively for finalized captures beneath an explicitly supplied MT5 directory, only in `MQL5/Files`. It counts `.partial` files and reports candidates without the required pair rather than silently omitting them. When several files are found it chooses the most recently modified horizon and short-window files; if no short-window file exists, it chooses the two most recently modified full-horizon files. The chosen filenames and counts are reported. Capture filenames and mtimes are local file metadata, not proof that a provider request was independently made.

When a second full horizon is used, the program derives an in-memory reference window containing its first 30 seconds, with matching source and candle metadata; the files themselves remain unchanged. Both horizons are validated, and the existing single-candidate replay checks the overlap and all 20 candles. Hard links to the same file, invalid identities, quote errors, sequence ambiguity, inconsistent overlaps, absent candles, and price disagreements are rejected. Two separate files can still contain cached or incomplete provider history; a match does not prove completeness.

If at least one pair is available, candles are read in one read-only transaction from the existing server 5 GOLD M15 dataset. A missing pair, rejection, or unresolved horizon remains visible. Individual observed stop/target outcomes are hypothetical, based on the first returned quote as signal time, an assumed one-second entry delay, and zero additional exit delay. An unresolved position has no modeled timeout exit. No P&L, actual fill, order, portfolio metric, or overall strategy conclusion is produced. Slippage, commissions and financing are not modeled. Raw broker labels are not verified UTC timestamps.

The existing `ResearchRawQuoteHorizon` script can produce the two full-horizon files: run it twice with the same `CandidateBarOpenSeconds`, waiting for `RAW_HORIZON COMPLETE` each time. It checks the connected demo server, 20 contiguous closed bars, and a seven-day age limit. Failed requests leave partial files, and MT5 may synchronize more history into its cache than the returned quote window. Existing short-window captures can serve as the second file instead.

```sh
node scripts/gold5-multi-candidate-replay.cjs ABSOLUTE_MT5_ROOT BAR_SECONDS [BAR_SECONDS ...]
node --test test/gold5-multi-candidate-replay.test.js
```
