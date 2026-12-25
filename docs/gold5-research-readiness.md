# Server 5 GOLD research readiness

`scripts/gold5-research-readiness.cjs` reads the most recent 10,000 stored M15
candles and historical-tick spread samples for `XM-MT5 / XMGlobal-MT5 5 /
GOLD` using a read-only database transaction. It identifies potential next-bar
windows from the existing gold session *signal geometry*. This is an
exploratory dataset check, not the preregistered `GOLD#` study. No data is
relabelled or mixed across servers.

Only closed-candle signal information and the existence of a contiguous next
bar are used for selection; no entry price, stop, target, fill or return is
used. A selected window is not proof that an order could have been placed or
that the strategy would enter. The printed times are raw broker labels in epoch
seconds; they must not be assumed to be UTC clock times.

The sample-coverage counts distinguish exact, later, missing and invalid or
ambiguous historical-tick samples at the selected windows. Those samples still
do not prove that they are the first ticks or that provider history is
complete. The original exact-time guard remains unchanged.

Optionally pass the path to a finalized raw quote capture as the first
argument. The script verifies the capture and runs a purely synthetic
plumbing check: it pretends a decision occurred at the first returned quote and
checks that long and short entries use the next returned quote's ask and bid.
This synthetic decision is not a strategy signal. The supplied capture need
not correspond to any selected historical candidate. Stop/target distances in
this check are artificial; no result, P&L or performance is reported.

Run after the project has been built and the database container is running:

```bash
node scripts/gold5-research-readiness.cjs /path/to/finalized-capture.json
```

Omit the capture path to run only the read-only candidate coverage diagnostic.
The tool does not run the strategy backtest, place orders, write database rows,
or establish that the provider returned every tick or an executable fill.
