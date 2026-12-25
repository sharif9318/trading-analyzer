'use strict';

// This examines one small MT5 capture; it never performs a trade or backtest.
const fs = require('node:fs');
const MAX_FILE_BYTES = 8 * 1024 * 1024;
const MAX_TICKS = 25000;

function integer(value, label) {
  if (!Number.isSafeInteger(value) || value < 0) throw new Error(`${label} must be a nonnegative safe integer`);
  return value;
}

function inspectQuoteWindow(data) {
  if (!data || data.format !== 'mt5-raw-quote-window-v1' || !data.request || !data.metadata || !Array.isArray(data.ticks)) {
    throw new Error('Not a complete raw quote window');
  }
  const r = data.request;
  const m = data.metadata;
  if (r.source !== 'XM-MT5' || r.server !== 'XMGlobal-MT5 5' || r.symbol !== 'GOLD' ||
      r.recordsKind !== 'raw-quote-updates' || r.copyMode !== 'COPY_TICKS_INFO' || r.error !== 0) {
    throw new Error('Unexpected source identity, copy mode, or provider error');
  }
  const fromMs = integer(r.fromMs, 'request.fromMs');
  const throughMs = integer(r.throughMs, 'request.throughMs');
  const barOpenMs = integer(m.barOpenMs, 'metadata.barOpenMs');
  if (fromMs !== barOpenMs || throughMs < fromMs || throughMs - fromMs >= 300000) {
    throw new Error('Capture range is invalid or exceeds five minutes');
  }
  if (!Number.isFinite(m.barOpenPrice) || m.barOpenPrice <= 0 ||
      (m.chartPriceBasis !== 'bid' && m.chartPriceBasis !== 'last')) {
    throw new Error('Candle price or price basis is invalid');
  }
  if (integer(m.tickCount, 'metadata.tickCount') !== data.ticks.length || data.ticks.length > MAX_TICKS) {
    throw new Error('Returned tick count does not match the file');
  }

  let previous = -1;
  let ties = 0;
  let ineligible = 0;
  for (const tick of data.ticks) {
    if (!tick || typeof tick !== 'object') throw new Error('Tick is invalid');
    const timeMs = integer(tick.timeMs, 'tick.timeMs');
    if (timeMs < fromMs || timeMs > throughMs || timeMs < previous) {
      throw new Error('Tick timestamp is outside the range or reversed');
    }
    if (timeMs === previous) ties++;
    if (!Number.isFinite(tick.bid) || !Number.isFinite(tick.ask) ||
        !Number.isSafeInteger(tick.flags) || tick.flags < 0 || tick.flags > 0xffffffff) {
      throw new Error('Tick prices or flags are invalid');
    }
    if (tick.bid <= 0 || tick.ask <= tick.bid) ineligible++;
    previous = timeMs;
  }
  if (integer(m.sameTimestampPairs, 'metadata.sameTimestampPairs') !== ties ||
      integer(m.replayIneligibleQuotes, 'metadata.replayIneligibleQuotes') !== ineligible) {
    throw new Error('Quote quality counts do not match the file');
  }
  const first = data.ticks[0];
  const tolerance = first ? Math.max(1e-8, Math.max(Math.abs(first.bid), Math.abs(m.barOpenPrice)) * 1e-10) : 0;
  const compareBid = !!first && m.chartPriceBasis === 'bid' && first.bid > 0;
  return {
    purpose: 'bounded-provider-quote-window-inspection-only',
    source: r.source, server: r.server, symbol: r.symbol,
    barOpenMs, requestFromMs: fromMs, requestThroughMs: throughMs,
    chartPriceBasis: m.chartPriceBasis,
    ticksReturned: data.ticks.length,
    firstReturnedDelayMs: first ? first.timeMs - barOpenMs : null,
    firstReturnedBidMatchesBarOpen: compareBid ? Math.abs(first.bid - m.barOpenPrice) <= tolerance : null,
    sameMillisecondPairs: ties,
    replayIneligibleQuotes: ineligible,
    passesQuoteSequenceChecks: data.ticks.length > 0 && ties === 0 && ineligible === 0,
    limitation: 'Provider-returned ticks only. Zero reported error does not prove complete history or executable fills; no signal or profitability was evaluated.',
  };
}

function main(filePath) {
  if (!filePath || !filePath.endsWith('.json')) throw new Error('Provide a finalized .json capture path');
  const stat = fs.statSync(filePath);
  if (!stat.isFile() || stat.size > MAX_FILE_BYTES) throw new Error('Capture is not a file or exceeds 8 MiB');
  // Some Windows/Wine text writers include a UTF-8 byte-order mark.
  const data = JSON.parse(fs.readFileSync(filePath, 'utf8').replace(/^\uFEFF/, ''));
  process.stdout.write(`${JSON.stringify(inspectQuoteWindow(data), null, 2)}\n`);
}

if (require.main === module) {
  try { main(process.argv[2]); }
  catch (error) { process.stderr.write(`Inspection failed: ${error.message}\n`); process.exitCode = 1; }
}

module.exports = { inspectQuoteWindow };
