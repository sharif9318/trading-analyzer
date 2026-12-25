# Exploratory GOLD quote-horizon capture

This collector is separate from the registered `GOLD#` / `XMGlobal-MT5 9` study. It captures one exploratory candidate for `GOLD` on a connected `XMGlobal-MT5 5` **demo** account. It does not place orders, call the backend, change the database, or compute profit or a strategy result. The source uses `COPY_TICKS_INFO` and records the quote updates MT5 returns, not a promise of every kind of market tick.

The default `CandidateBarOpenSeconds` is `1796048100`. It is a raw broker bar label, not a statement about its UTC conversion. The source requires the candidate to be M15-aligned, within seven days according to the server clock, and followed by 20 closed consecutive M15 bars. A legitimate session closure or missing bar makes the script stop. It requests the entry bar and 19 following bars in 20 adjacent, inclusive millisecond chunks. The requested interval ends one millisecond before the 21st bar; it does not include an execution quote at or after that boundary. Modeling a time-limit exit will need an explicit later-quote and latency policy.

Each returned chunk must be nonempty, error-free, ordered, and within its requested interval. The collector stops on reported errors, including timeouts with positive tick counts, gaps in bar labels, and write errors. It limits a chunk to 25,000 quotes and a whole capture to 250,000 quotes, though MT5 may allocate or synchronize data before it returns a request and may use additional disk space for its history cache. Same-millisecond quotes and nonpositive, zero-spread, or crossed quotes are preserved and counted. They cause the existing strict sequence checks to fail; they are never silently reordered or dropped.

A successful run writes a uniquely named local `.json` under MT5's `MQL5/Files`. A failure after writing starts leaves a `.partial` file, which the inspector refuses to open. Avoid editing a capture. The inspector accepts at most 32 MiB and checks identity, timing, chunk counts and quality. It compares the first returned bid with the candle open only for bid-based charts. Optionally, pass the earlier 30-second capture as a second argument to check whether the overlapping returned sequences agree:

```sh
node src/analysis/inspect-research-quote-horizon.cjs HORIZON.json EARLIER_WINDOW.json
```

A discrepancy needs investigation. Matching requests, contiguous bars, a matching candle open, and zero reported errors still do **not** prove that the broker supplied a complete tick history or that any quote was an executable fill. The inspector reports no signal, stop, exit, or performance. The existing exact-entry backtest guard is unchanged.

Tests:

```sh
node --test test/inspect-research-quote-horizon.test.js
node scripts/verify-raw-quote-horizon.cjs
```

The second test translates the collector's control flow to C++ with mocked MT5 and file APIs. It checks safety and JSON plumbing, but does not replace compilation in MetaEditor or a real provider request.
