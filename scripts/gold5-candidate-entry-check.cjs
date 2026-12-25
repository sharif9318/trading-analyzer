'use strict';

// Historical research plumbing only: no orders, database writes or P&L.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { SQL, parseCandles, findCandidateEntries } = require('./gold5-research-readiness.cjs');
const { inspectQuoteWindow } = require('../src/analysis/inspect-research-quote-window.cjs');
const { replayTickWindow } = require('../src/analysis/research-tick-replay.cjs');

const ASSUMED_LATENCY_MS = 1000;

function samePrice(a, b) {
  return Number.isFinite(a) && Number.isFinite(b) && a > 0 && b > 0 &&
    Math.abs(a - b) <= Math.max(1e-8, Math.max(Math.abs(a), Math.abs(b)) * 1e-10);
}

function checkCandidateEntry(data, capture, helpers) {
  const inspection = inspectQuoteWindow(capture);
  if (!inspection.passesQuoteSequenceChecks || inspection.chartPriceBasis !== 'bid' ||
      inspection.firstReturnedBidMatchesBarOpen !== true) {
    throw new Error('Capture has ambiguous quotes or cannot be aligned to a bid-based candle open');
  }
  if (inspection.barOpenMs % 1000 !== 0) throw new Error('Capture does not identify a whole-second bar label');
  const entrySeconds = inspection.barOpenMs / 1000;
  const candles = parseCandles(data.candles);
  const { candidates } = findCandidateEntries(candles, helpers);
  const matches = candidates.filter((row) => row.entryBarOpenSeconds === entrySeconds);
  if (matches.length !== 1) throw new Error('Capture does not match one selected historical candidate');

  const features = helpers.buildFeatures(candles);
  const signalIndex = features.findIndex((bar) => bar.openTime === matches[0].signalBarOpenSeconds);
  const entryIndex = features.findIndex((bar) => bar.openTime === entrySeconds);
  if (signalIndex < 0 || entryIndex < 0 || !samePrice(features[entryIndex].open, capture.metadata.barOpenPrice)) {
    throw new Error('Capture and stored candle prices or timestamps do not agree');
  }
  const signal = features[signalIndex];
  const day = helpers.brokerDateKey(signal.openTime);
  const refIndices = [];
  for (let i = 0; i < features.length; i++) {
    const bar = features[i];
    const hour = helpers.brokerHour(bar.openTime);
    if (helpers.brokerDateKey(bar.openTime) === day &&
        hour >= helpers.rules.referenceStartBrokerHour && hour < helpers.rules.referenceEndBrokerHourExclusive) {
      refIndices.push(i);
    }
  }
  if (!helpers.isCompleteReferenceSession(features, refIndices)) throw new Error('Reference session is incomplete');
  const referenceHigh = Math.max(...refIndices.map((i) => features[i].high));
  const referenceLow = Math.min(...refIndices.map((i) => features[i].low));
  const direction = signal.close > referenceHigh ? 'long' : signal.close < referenceLow ? 'short' : null;
  if (!direction || !Number.isFinite(signal.atr14) || signal.atr14 <= 0) throw new Error('Signal geometry is invalid');

  // Hypothesis only: the closed-bar signal is assumed observable when the
  // first returned quote of the next bar arrives. The provider response does
  // not establish this was the first market tick or a fill.
  const firstQuoteMs = capture.ticks[0].timeMs;
  const afterLatency = firstQuoteMs + ASSUMED_LATENCY_MS;
  if (!Number.isSafeInteger(afterLatency)) throw new Error('Decision time is not safely representable');
  const entryTick = capture.ticks.find((tick) => tick.timeMs > afterLatency);
  const base = {
    purpose: 'historical-candidate-entry-plumbing-only',
    dataset: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', timeframe: 'PERIOD_M15' },
    registeredStrategy: false,
    signalBarOpenSeconds: signal.openTime,
    entryBarOpenSeconds: entrySeconds,
    historicalCandidateDirection: direction,
    assumedSignalObservableAtMs: firstQuoteMs,
    assumedLatencyMs: ASSUMED_LATENCY_MS,
    laterExitQuotesEvaluated: false,
    limitation: 'Hypothetical timing only: the first provider-returned quote and one-second latency are assumptions, not proof of actual signal timing, complete history or executable fills. No later exit quote, P&L or strategy performance was evaluated.',
  };
  if (!entryTick) return { ...base, entryQuote: null, result: 'no-later-quote-in-captured-window' };

  const entryPrice = direction === 'long' ? entryTick.ask : entryTick.bid;
  const boundaryDistance = direction === 'long' ? entryPrice - referenceHigh : referenceLow - entryPrice;
  const stopDistance = Math.max(boundaryDistance, signal.atr14 * helpers.rules.stopAtrFloor);
  const targetDistance = stopDistance * helpers.rules.rewardRisk;
  const replay = replayTickWindow({
    request: capture.request,
    ticks: capture.ticks,
    decisionMs: firstQuoteMs,
    latencyMs: ASSUMED_LATENCY_MS,
    entryDeadlineMs: entryTick.timeMs,
    exitHorizonMs: entryTick.timeMs,
    direction, stopDistance, targetDistance,
  });
  const side = direction === 'long' ? 'ask' : 'bid';
  if (!replay.entry || replay.entry.timeMs !== entryTick.timeMs ||
      replay.entry.price !== entryPrice || replay.entry.quoteSide !== side) {
    throw new Error('Replay did not select the expected recorded entry quote');
  }
  // The replay may check an immediate stop against the entry quote's other
  // side, but is not allowed to inspect any later exit quote. Do not expose a
  // stop/target status: 30 seconds is not the strategy's exit horizon.
  return {
    ...base,
    result: 'hypothetical-entry-quote-found',
    entryQuote: { timeMs: entryTick.timeMs, side, delayAfterAssumedSignalMs: entryTick.timeMs - firstQuoteMs },
  };
}

function main() {
  const repo = process.env.TA_REPO || path.join(os.homedir(), 'Desktop', 'trading-analyzer-recovered');
  const file = process.argv[2];
  if (!file || !file.endsWith('.json')) throw new Error('Provide a finalized candidate capture .json file');
  const stat = fs.statSync(file);
  if (!stat.isFile() || stat.size > 8 * 1024 * 1024) throw new Error('Capture is not a file or exceeds 8 MiB');
  const capture = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
  const { buildFeatures } = require(path.join(repo, 'dist', 'analysis', 'indicators.js'));
  const { brokerHour } = require(path.join(repo, 'dist', 'analysis', 'backtest.js'));
  const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(repo, 'dist', 'analysis', 'session-breakout.js'));
  const raw = execFileSync('docker', [
    'exec', '-i', 'trading-analyzer-postgres-1', 'sh', '-c',
    'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
  ], { input: SQL, encoding: 'utf8', timeout: 30000, maxBuffer: 16 * 1024 * 1024 });
  const result = checkCandidateEntry(JSON.parse(raw.trim()), capture, {
    buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
  });
  process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
}

if (require.main === module) {
  try { main(); }
  catch (error) { process.stderr.write(`Candidate check failed: ${error.message}\n`); process.exitCode = 1; }
}

module.exports = { ASSUMED_LATENCY_MS, checkCandidateEntry };
