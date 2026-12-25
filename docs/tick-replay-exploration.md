# Exploratory tick-timed replay foundation

This independent module is not wired into an API, live trading, or the
preregistered `GOLD#` backtest. It does not generate a profitability report.
Its purpose is to test a possible event-time execution model with synthetic or
explicitly supplied raw quote streams.

The replay selects the first provider-returned quote strictly after the signal
is available plus a configured latency, subject to an entry deadline. Long
entries use ask and exits use bid; short entries use bid and exits use ask.
Stops and targets are evaluated on the recorded quote sequence, including the
entry quote's opposite side. A position with no stop or target by the horizon
remains unresolved; the module does not invent a timeout fill.

The caller must provide `decisionMs` as the moment the closed-bar signal was
actually available, not simply the scheduled bar boundary. The module does not
prove when a candle closed or when a signal was computed. All timestamps must
use the same broker clock and millisecond units.

The input requires a source/server/symbol identity, a raw-quote-stream
assertion, a zero provider request error and a reported request window covering
the replay window. Reversed or same-millisecond quote ordering, invalid prices,
out-of-range ticks and incomplete requests are rejected. An error-free response
does not prove the broker has supplied every historical tick. The raw-stream
assertion is supplied by the caller and is not independently verified.

The existing `spread_observations` table keeps at most one historical sample
per M15 bucket and does not record sufficient request provenance. Do not pass
those bucket samples as a raw stream. A future collector needs to retain the
returned quote sequence, timestamps, symbol/server identity and request bounds
and status. Preserve old observations separately and audit data quality before
attempting a research backtest.

These idealized quotes do not establish executable fills or model slippage,
commissions, swaps, liquidity, financing, gap handling beyond observed quote
prices, timeout exits or trading-session outages. No conclusion about actual
profitability should be drawn from this foundation. `GOLD` on server 5 is a
separate prospective study; it is not relabeled as `GOLD#`.
