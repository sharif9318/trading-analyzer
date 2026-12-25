# Bounded raw-quote collection

`mt5/ResearchRawQuoteWindow.mq5` is an exploratory capture for a connected
`XMGlobal-MT5 5` demo account and `GOLD`. Its default request is the first
30 seconds of the most recently closed M15 bar. Inputs limit the window to
1–300 seconds and closed-bar shift to 1–10; more than 25,000 returned ticks
are refused. This limits the exported file, although MT5 may synchronize or
cache additional history while fulfilling the request.

The script records the source, server, symbol, requested time bounds, provider
error code, bar's price basis, returned quote sequence, quote flags and counts
of duplicate millisecond timestamps and quotes ineligible for the current
replay. It does not place orders, call the backend or write to PostgreSQL.
It creates a `.partial` file first and moves it to `.json` only after all
writes succeed. Existing finalized captures are not overwritten.

Run only after compiling the script in MetaEditor. Its output is in that
terminal's `MQL5/Files` folder, and the Experts log reports the final filename.
Inspect a finalized file with:

```bash
node src/analysis/inspect-research-quote-window.cjs /path/to/capture.json
```

The inspection reports counts and timing only. A zero provider error, a price
match or passing quote-sequence checks does not establish complete broker
history, an actual signal time or an executable fill. No strategy or
profitability result is generated. Same-millisecond quotes are preserved in
the capture, but the current replay foundation rejects their ordering as
ambiguous. Zero or crossed quotes are also preserved and reported; the current
replay refuses them.

The `request` and `ticks` fields have the shape required by the exploratory
replay foundation. A future strategy must independently supply the time at
which its signal was actually observable, latency, entry deadline, direction,
stop, target and horizon. A single short capture is not adequate for a
historical study, and no bucket-only spread samples should be substituted for
the raw tick sequence.
