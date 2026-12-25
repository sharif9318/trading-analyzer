# Historical candidate entry-timing check

`scripts/gold5-candidate-entry-check.cjs` is a read-only research diagnostic
for `XM-MT5 / XMGlobal-MT5 5 / GOLD`. It is not a live signal or the
preregistered `GOLD#` study, places no orders and reports no profitability.

The tool validates a finalized raw-quote capture, finds its matching historical
candidate in the latest 10,000 stored M15 candles, and requires a complete
reference session. The signal direction is determined solely from the prior
closed signal bar and reference range. The capture must be bid-based, its first
returned bid must match its MT5 candle open, and that open must also match the
stored candle. Ambiguous timestamps, ineligible quotes, request errors and
identity mismatches fail closed.

For the timing exercise only, the signal is assumed to become observable at
the first **provider-returned** quote of the entry bar. After an illustrative,
unmeasured 1,000 ms latency, the replay selects the next returned ask for a
long or bid for a short. Equality at the latency boundary is excluded because
millisecond labels cannot establish event order. The tool reports timestamps
and quote side only, not the quote price, trade outcome or P&L. The replay may
check an immediate stop using the other side of the entry quote, but does not
inspect any later exit quote or report that status.

An error-free response and matching price do not prove that the broker returned
every historical tick, that the first returned quote was the first actual tick,
when a real application computed the signal, or that an order could fill at
the quote. The 1,000 ms latency is an example, not a measured value or a
preregistered assumption. A 30-second capture does not cover the strategy's
potential exit horizon and cannot be used to assess performance.

After the project has been built and the database container is running:

```bash
node scripts/gold5-candidate-entry-check.cjs /path/to/finalized-candidate-capture.json
```

If the capture is not a current selected candidate, the stored candle differs,
or no later quote exists in the short window, the tool stops or reports no
entry rather than manufacturing data. All numeric times are raw broker labels;
they should not be interpreted as UTC clock times without separate validation.
