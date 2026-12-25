# Exploratory single-candidate GOLD quote replay

`scripts/gold5-candidate-horizon-replay.cjs` tests one historical provider-quote path. It is separate from the registered `GOLD#` study and the production backtest guard. It makes no orders or database changes, and computes no P&L or strategy-level performance.

The tool reads a 20-bar horizon capture and the earlier short entry-window capture. It rejects provider errors, ambiguous or ineligible quotes, mismatched broker/symbol identities, incomplete or noncontiguous chunks, mismatched overlaps, wrong chart basis and a missing candidate. It reads the latest 10,000 `XM-MT5` / `XMGlobal-MT5 5` / `GOLD` M15 candles in a read-only transaction, requires all 20 corresponding candles, compares each first returned bid with the stored open and requires all returned bids to fit that candle's stored low/high within tolerance. A mismatch blocks the replay; it does not say which source is wrong. Passing these checks does not prove completeness.

The earlier entry check supplies the historical candidate and assumes the signal is observable at the first provider-returned quote of the entry bar, then uses an illustrative, **unmeasured** one-second entry delay. For a long it enters at ask and checks later bid quotes; for a short it enters at bid and checks later ask quotes. Stop distance uses the reference-range boundary with the signal-bar ATR floor, and target distance uses the existing rule geometry. The same signal, entry timestamp and quote side must match the earlier check. All calculations use raw broker labels, not verified UTC times.

The research primitive treats the first returned quote crossing a stop or target as its observed trigger, including the opposite side of the entry quote for an immediate stop. It assumes zero additional delay after a trigger: this is optimistic, not a claim about an executable fill. Actual broker triggering and execution can differ. There is no modeled commission, financing, slippage, position sizing or fill liquidity.

The captured window stops immediately before the next bar following the 20-bar horizon. When no stop or target is observed, the output is `unresolved-at-horizon`; it does not invent a time-limit exit. A separate, explicit later-quote and latency policy and suitable data would be needed to model that exit. A single outcome cannot establish whether the strategy works or is profitable, and error-free, matching responses cannot prove complete history or a real fill.

Usage after building the project and starting the existing database:

```sh
node scripts/gold5-candidate-horizon-replay.cjs HORIZON.json EARLIER_WINDOW.json
node --test test/gold5-candidate-horizon-replay.test.js
```
