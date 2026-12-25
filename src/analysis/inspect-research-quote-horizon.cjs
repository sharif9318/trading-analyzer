'use strict';

// Bounded raw-quote inspection only: no orders, database writes or P&L.
const fs = require('node:fs');
const { inspectQuoteWindow } = require('./inspect-research-quote-window.cjs');
const MAX_BYTES = 32 * 1024 * 1024;
const MAX_TICKS = 250000;
const MAX_TICKS_PER_BAR = 25000;
const BARS = 20;
const BAR_MS = 900000;

function integer(value, label) {
  if (!Number.isSafeInteger(value) || value < 0) throw new Error(`${label} must be a nonnegative safe integer`);
  return value;
}

function inspectQuoteHorizon(data) {
  if (!data || data.format !== 'mt5-raw-quote-horizon-v1' || !data.request || !data.metadata ||
      !Array.isArray(data.chunks) || !data.summary) throw new Error('Not a finalized raw quote horizon');
  const r = data.request, m = data.metadata, summary = data.summary;
  if (r.source !== 'XM-MT5' || r.server !== 'XMGlobal-MT5 5' || r.symbol !== 'GOLD' ||
      r.recordsKind !== 'raw-quote-updates' || r.copyMode !== 'COPY_TICKS_INFO' || r.error !== 0) {
    throw new Error('Unexpected source identity, copy mode or provider error');
  }
  const fromMs = integer(r.fromMs, 'request.fromMs');
  const throughMs = integer(r.throughMs, 'request.throughMs');
  if (!Number.isSafeInteger(fromMs + BARS * BAR_MS) || fromMs % BAR_MS !== 0 ||
      throughMs !== fromMs + BARS * BAR_MS - 1 || integer(m.barOpenMs, 'metadata.barOpenMs') !== fromMs ||
      m.barCount !== BARS || !Array.isArray(m.barOpenLabelsMs) || m.barOpenLabelsMs.length !== BARS ||
      data.chunks.length !== BARS) throw new Error('Horizon or closed-candle labels are incomplete');
  for (let i = 0; i < BARS; i++) {
    if (integer(m.barOpenLabelsMs[i], 'barOpenLabel') !== fromMs + i * BAR_MS) {
      throw new Error('Closed-candle labels are not contiguous');
    }
  }
  if (!Number.isFinite(m.barOpenPrice) || m.barOpenPrice <= 0 ||
      (m.chartPriceBasis !== 'bid' && m.chartPriceBasis !== 'last')) {
    throw new Error('Candle price or basis is invalid');
  }

  let count = 0, ties = 0, ineligible = 0, previous = -1, maxGapMs = 0, first = null;
  for (let i = 0; i < BARS; i++) {
    const chunk = data.chunks[i];
    if (!chunk || !Array.isArray(chunk.ticks) || chunk.copyError !== 0 ||
        integer(chunk.fromMs, 'chunk.fromMs') !== fromMs + i * BAR_MS ||
        integer(chunk.throughMs, 'chunk.throughMs') !== fromMs + (i + 1) * BAR_MS - 1 ||
        integer(chunk.tickCount, 'chunk.tickCount') !== chunk.ticks.length ||
        chunk.ticks.length < 1 || chunk.ticks.length > MAX_TICKS_PER_BAR) {
      throw new Error('A quote chunk is missing, incomplete or outside its range');
    }
    count += chunk.ticks.length;
    if (count > MAX_TICKS) throw new Error('Too many quotes in capture');
    for (const tick of chunk.ticks) {
      if (!tick || typeof tick !== 'object') throw new Error('Tick is invalid');
      const time = integer(tick.timeMs, 'tick.timeMs');
      if (time < chunk.fromMs || time > chunk.throughMs || time < previous) {
        throw new Error('Tick timestamp is outside its chunk or reversed');
      }
      if (!Number.isFinite(tick.bid) || !Number.isFinite(tick.ask) ||
          !Number.isSafeInteger(tick.flags) || tick.flags < 0 || tick.flags > 0xffffffff) {
        throw new Error('Tick prices or flags are invalid');
      }
      if (first === null) first = tick;
      if (time === previous) ties++;
      if (previous >= 0) maxGapMs = Math.max(maxGapMs, time - previous);
      if (tick.bid <= 0 || tick.ask <= tick.bid) ineligible++;
      previous = time;
    }
  }
  if (integer(summary.tickCount, 'summary.tickCount') !== count ||
      integer(summary.sameTimestampPairs, 'summary.sameTimestampPairs') !== ties ||
      integer(summary.replayIneligibleQuotes, 'summary.replayIneligibleQuotes') !== ineligible) {
    throw new Error('Summary counts do not match the quote sequence');
  }
  const tolerance = Math.max(1e-8, Math.max(Math.abs(first.bid), Math.abs(m.barOpenPrice)) * 1e-10);
  const firstBidMatchesOpen = m.chartPriceBasis === 'bid' && first.bid > 0
    ? Math.abs(first.bid - m.barOpenPrice) <= tolerance : null;
  return {
    purpose: 'bounded-provider-quote-horizon-inspection-only',
    source: r.source, server: r.server, symbol: r.symbol,
    barOpenMs: fromMs, requestThroughMs: throughMs, bars: BARS,
    chartPriceBasis: m.chartPriceBasis, ticksReturned: count,
    firstReturnedDelayMs: first.timeMs - fromMs,
    firstReturnedBidMatchesBarOpen: firstBidMatchesOpen,
    sameMillisecondPairs: ties, replayIneligibleQuotes: ineligible,
    maximumInterQuoteGapMs: maxGapMs,
    passesQuoteSequenceChecks: ties === 0 && ineligible === 0,
    passesEntryAlignmentChecks: ties === 0 && ineligible === 0 && firstBidMatchesOpen === true,
    limitation: 'Provider-returned quotes only. Reported request success and consecutive bar labels do not prove complete tick history or executable fills. No signal, exit or profitability was evaluated.',
  };
}

function compareOverlappingWindow(horizon, window) {
  const h = inspectQuoteHorizon(horizon);
  const w = inspectQuoteWindow(window);
  if (h.barOpenMs !== w.barOpenMs || window.request.throughMs > horizon.chunks[0].throughMs ||
      h.chartPriceBasis !== w.chartPriceBasis ||
      Math.abs(horizon.metadata.barOpenPrice - window.metadata.barOpenPrice) >
        Math.max(1e-8, Math.max(Math.abs(horizon.metadata.barOpenPrice), Math.abs(window.metadata.barOpenPrice)) * 1e-10)) {
    throw new Error('The reference window does not match the horizon entry bar');
  }
  const ticks = horizon.chunks[0].ticks.filter(t => t.timeMs <= window.request.throughMs);
  const prior = window.ticks;
  let firstDifferenceIndex = null;
  for (let i = 0; i < Math.max(ticks.length, prior.length); i++) {
    const a = ticks[i], b = prior[i];
    if (!a || !b || a.timeMs !== b.timeMs || a.bid !== b.bid || a.ask !== b.ask || a.flags !== b.flags) {
      firstDifferenceIndex = i;
      break;
    }
  }
  return {
    horizonQuotesInOverlap: ticks.length,
    earlierWindowQuotes: prior.length,
    sameSequence: firstDifferenceIndex === null,
    firstDifferenceIndex,
    limitation: 'A match between two requests does not prove complete history or executable fills.',
  };
}

function readCapture(filePath, limit) {
  if (!filePath || !filePath.endsWith('.json')) throw new Error('Provide a finalized .json capture path');
  const stat = fs.statSync(filePath);
  if (!stat.isFile() || stat.size > limit) throw new Error('Capture is not a file or exceeds its size limit');
  return JSON.parse(fs.readFileSync(filePath, 'utf8').replace(/^\uFEFF/, ''));
}

function main(filePath, referencePath) {
  const data = readCapture(filePath, MAX_BYTES);
  const result = inspectQuoteHorizon(data);
  if (referencePath) result.earlierWindowComparison = compareOverlappingWindow(data, readCapture(referencePath, 8 * 1024 * 1024));
  process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
}

if (require.main === module) {
  try { main(process.argv[2], process.argv[3]); }
  catch (error) { process.stderr.write(`Inspection failed: ${error.message}\n`); process.exitCode = 1; }
}

module.exports = { inspectQuoteHorizon, compareOverlappingWindow };
