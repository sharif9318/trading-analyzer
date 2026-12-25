'use strict';

// One exploratory provider-quote replay. No orders, database writes or P&L.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { parseCandles } = require('./gold5-research-readiness.cjs');
const { checkCandidateEntry, ASSUMED_LATENCY_MS } = require('./gold5-candidate-entry-check.cjs');
const { inspectQuoteHorizon, compareOverlappingWindow } = require('../src/analysis/inspect-research-quote-horizon.cjs');
const { replayTickWindow } = require('../src/analysis/research-tick-replay.cjs');

const SQL = `
BEGIN READ ONLY;
SET LOCAL statement_timeout = '25s';
WITH recent AS (
  SELECT open_time, open, high, low, close, tick_volume
  FROM market_candles
  WHERE (source, server, symbol, timeframe) =
    ('XM-MT5', 'XMGlobal-MT5 5', 'GOLD', 'PERIOD_M15')
  ORDER BY open_time DESC LIMIT 10000
)
SELECT json_build_object('candles', COALESCE((SELECT json_agg(json_build_object(
  'openTime', open_time::text, 'open', open, 'high', high,
  'low', low, 'close', close, 'tickVolume', tick_volume::text
) ORDER BY open_time) FROM recent), '[]'::json))::text;
COMMIT;`;

function tolerance(a, b) { return Math.max(1e-8, Math.max(Math.abs(a), Math.abs(b)) * 1e-10); }
function samePrice(a, b) {
  return Number.isFinite(a) && Number.isFinite(b) && a > 0 && b > 0 && Math.abs(a - b) <= tolerance(a, b);
}

function replayCandidateHorizon(data, horizon, earlierWindow, helpers) {
  const inspection = inspectQuoteHorizon(horizon);
  if (!inspection.passesEntryAlignmentChecks) throw new Error('Horizon cannot be aligned to a bid-based entry candle');
  const overlap = compareOverlappingWindow(horizon, earlierWindow);
  if (!overlap.sameSequence) throw new Error('The earlier capture and the horizon differ within their overlap');
  const candidate = checkCandidateEntry(data, earlierWindow, helpers);
  if (candidate.result !== 'hypothetical-entry-quote-found' || !candidate.entryQuote) {
    throw new Error('No hypothetical entry was found in the earlier candidate window');
  }
  if (helpers.rules.maxHoldingBars !== 20) throw new Error('Capture horizon does not match the rule horizon');

  const candles = parseCandles(data.candles);
  const byTime = new Map(candles.map(row => [row.openTime, row]));
  // A bid-chart candle and the provider-returned quote path must not visibly
  // disagree. This is a consistency check, not proof that history is complete.
  for (let i = 0; i < horizon.chunks.length; i++) {
    const chunk = horizon.chunks[i];
    const candle = byTime.get(chunk.fromMs / 1000);
    if (!candle) throw new Error(`Stored candle is missing for horizon bar ${i + 1}`);
    if (!samePrice(chunk.ticks[0].bid, candle.open)) throw new Error(`First returned bid disagrees with stored open in horizon bar ${i + 1}`);
    for (const quote of chunk.ticks) {
      if (quote.bid < candle.low - tolerance(quote.bid, candle.low) ||
          quote.bid > candle.high + tolerance(quote.bid, candle.high)) {
        throw new Error(`Returned bid lies outside the stored candle in horizon bar ${i + 1}`);
      }
    }
  }
  const features = helpers.buildFeatures(candles);
  const signal = features.find(row => row.openTime === candidate.signalBarOpenSeconds);
  if (!signal || !Number.isFinite(signal.atr14) || signal.atr14 <= 0) throw new Error('Signal ATR is unavailable');
  const day = helpers.brokerDateKey(signal.openTime);
  const reference = [];
  for (let i = 0; i < features.length; i++) {
    const row = features[i], hour = helpers.brokerHour(row.openTime);
    if (helpers.brokerDateKey(row.openTime) === day && hour >= helpers.rules.referenceStartBrokerHour &&
        hour < helpers.rules.referenceEndBrokerHourExclusive) reference.push(i);
  }
  if (!helpers.isCompleteReferenceSession(features, reference)) throw new Error('Reference session is incomplete');
  const referenceHigh = Math.max(...reference.map(i => features[i].high));
  const referenceLow = Math.min(...reference.map(i => features[i].low));
  const direction = signal.close > referenceHigh ? 'long' : signal.close < referenceLow ? 'short' : null;
  if (!direction || direction !== candidate.historicalCandidateDirection) throw new Error('Signal direction does not match the entry check');
  const ticks = horizon.chunks.flatMap(chunk => chunk.ticks);
  const entryTick = ticks.find(tick => tick.timeMs === candidate.entryQuote.timeMs);
  if (!entryTick) throw new Error('Hypothetical entry quote is missing from the horizon');
  const entryPrice = direction === 'long' ? entryTick.ask : entryTick.bid;
  const boundaryDistance = direction === 'long' ? entryPrice - referenceHigh : referenceLow - entryPrice;
  const stopDistance = Math.max(boundaryDistance, signal.atr14 * helpers.rules.stopAtrFloor);
  const targetDistance = stopDistance * helpers.rules.rewardRisk;
  const replay = replayTickWindow({
    request: horizon.request, ticks, decisionMs: candidate.assumedSignalObservableAtMs,
    latencyMs: ASSUMED_LATENCY_MS, entryDeadlineMs: candidate.entryQuote.timeMs,
    exitHorizonMs: horizon.request.throughMs, direction, stopDistance, targetDistance,
  });
  if (!replay.entry || replay.entry.timeMs !== candidate.entryQuote.timeMs ||
      replay.entry.quoteSide !== candidate.entryQuote.side || replay.entry.price !== entryPrice) {
    throw new Error('Full-horizon replay does not match the earlier entry check');
  }
  const status = replay.status === 'stop' ? 'stop-trigger-observed' :
    replay.status === 'target' ? 'target-trigger-observed' :
    replay.status === 'open-at-horizon' ? 'unresolved-at-horizon' : null;
  if (!status) throw new Error('Unexpected replay status');
  return {
    purpose: 'exploratory-single-candidate-provider-quote-replay',
    dataset: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', timeframe: 'PERIOD_M15' },
    registeredStrategy: false,
    signalBarOpenSeconds: candidate.signalBarOpenSeconds,
    entryBarOpenSeconds: candidate.entryBarOpenSeconds,
    direction,
    providerQuotes: inspection.ticksReturned,
    earlierWindowMatches: true,
    candleConsistency: 'all-20-opens-and-returned-bids-within-stored-ranges',
    assumptions: {
      signalObservableAtMs: candidate.assumedSignalObservableAtMs,
      entryLatencyMs: ASSUMED_LATENCY_MS,
      exitTriggerModel: 'first returned quote crossing stop or target; zero additional exit delay',
      timeoutExitMode: 'not-modeled',
    },
    hypotheticalEntry: replay.entry,
    stopPrice: replay.stopPrice,
    targetPrice: replay.targetPrice,
    outcome: status,
    triggerQuote: replay.exit,
    horizonThroughMs: horizon.request.throughMs,
    limitation: 'One hypothetical observation, not a live trade, executable fill or strategy performance. One-second entry latency is unmeasured; zero-delay exits are optimistic. Provider history may be incomplete. Slippage, commissions, financing and timeout exits are not modeled. Times use raw broker labels.',
  };
}

function readJson(file, maxBytes) {
  if (!file || !file.endsWith('.json')) throw new Error('Provide finalized horizon and earlier-window .json files');
  const stat = fs.statSync(file);
  if (!stat.isFile() || stat.size > maxBytes) throw new Error('A capture is missing or exceeds its size limit');
  return JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
}

function main() {
  const horizon = readJson(process.argv[2], 32 * 1024 * 1024);
  const window = readJson(process.argv[3], 8 * 1024 * 1024);
  const repo = process.env.TA_REPO || path.join(os.homedir(), 'Desktop', 'trading-analyzer-recovered');
  const { buildFeatures } = require(path.join(repo, 'dist', 'analysis', 'indicators.js'));
  const { brokerHour } = require(path.join(repo, 'dist', 'analysis', 'backtest.js'));
  const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(repo, 'dist', 'analysis', 'session-breakout.js'));
  const raw = execFileSync('docker', [
    'exec', '-i', 'trading-analyzer-postgres-1', 'sh', '-c',
    'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
  ], { input: SQL, encoding: 'utf8', timeout: 30000, maxBuffer: 16 * 1024 * 1024 });
  const result = replayCandidateHorizon(JSON.parse(raw.trim()), horizon, window, {
    buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
  });
  process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
}

if (require.main === module) {
  try { main(); }
  catch (error) { process.stderr.write(`Candidate replay failed: ${error.message}\n`); process.exitCode = 1; }
}

module.exports = { SQL, replayCandidateHorizon };
