'use strict';

// Read-only candidate selection and synthetic replay plumbing check.
// This does not change the preregistered GOLD# strategy or calculate P&L.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const M15_SECONDS = 900;
const SQL = `
BEGIN READ ONLY;
SET LOCAL statement_timeout = '25s';
WITH recent AS (
  SELECT open_time, open, high, low, close, tick_volume
  FROM market_candles
  WHERE (source, server, symbol, timeframe) =
    ('XM-MT5', 'XMGlobal-MT5 5', 'GOLD', 'PERIOD_M15')
  ORDER BY open_time DESC LIMIT 10000
), observations AS (
  SELECT bucket_open_time, observed_at_msc, bid, ask, spread_bps
  FROM spread_observations
  WHERE (source, server, symbol, timeframe, ingestion_kind) =
    ('XM-MT5', 'XMGlobal-MT5 5', 'GOLD', 'PERIOD_M15', 'historical-tick')
    AND bucket_open_time BETWEEN
      (SELECT MIN(open_time) FROM recent) AND (SELECT MAX(open_time) FROM recent)
)
SELECT json_build_object(
  'candles', COALESCE((SELECT json_agg(json_build_object(
    'openTime', open_time::text, 'open', open, 'high', high,
    'low', low, 'close', close, 'tickVolume', tick_volume::text
  ) ORDER BY open_time) FROM recent), '[]'::json),
  'observations', COALESCE((SELECT json_agg(json_build_object(
    'bucketOpenTime', bucket_open_time::text, 'observedAtMsc', observed_at_msc::text,
    'bid', bid, 'ask', ask, 'spreadBps', spread_bps
  )) FROM observations), '[]'::json)
)::text;
COMMIT;`;

function number(value) {
  if (value === null || value === undefined || String(value).trim() === '') return null;
  const result = Number(value);
  return Number.isFinite(result) ? result : null;
}

function timestamp(value) {
  const result = number(value);
  return Number.isSafeInteger(result) && result >= 0 ? result : null;
}

function parseCandles(rows) {
  if (!Array.isArray(rows) || rows.length === 0 || rows.length > 10000) {
    throw new Error('Expected 1–10,000 server 5 GOLD M15 candles');
  }
  let previous = -1;
  return rows.map((row) => {
    const c = {
      openTime: timestamp(row.openTime), open: number(row.open), high: number(row.high),
      low: number(row.low), close: number(row.close), tickVolume: timestamp(row.tickVolume),
    };
    if (c.openTime === null || c.openTime <= previous || c.tickVolume === null ||
        [c.open, c.high, c.low, c.close].some((v) => v === null || v <= 0) ||
        c.high < Math.max(c.open, c.close, c.low) || c.low > Math.min(c.open, c.close, c.high)) {
      throw new Error('Candles contain invalid prices, timestamps or ordering');
    }
    previous = c.openTime;
    return c;
  });
}

/**
 * Identify potential entry-bar labels using the existing rule geometry.
 * No P&L, fills or strategy decisions are produced. GOLD on server 5 remains
 * a distinct, exploratory dataset; it is never passed off as GOLD#.
 */
function findCandidateEntries(candles, helpers) {
  const { buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules } = helpers;
  const m15 = buildFeatures(candles);
  const days = new Map();
  for (let i = 0; i < m15.length; i++) {
    const key = brokerDateKey(m15[i].openTime);
    const indices = days.get(key) || [];
    indices.push(i);
    days.set(key, indices);
  }
  const candidates = [];
  let completeReferenceDays = 0;
  for (const [key, indices] of days) {
    const reference = indices.filter((i) => {
      const hour = brokerHour(m15[i].openTime);
      return hour >= rules.referenceStartBrokerHour && hour < rules.referenceEndBrokerHourExclusive;
    });
    if (!isCompleteReferenceSession(m15, reference)) continue;
    completeReferenceDays++;
    const high = Math.max(...reference.map((i) => m15[i].high));
    const low = Math.min(...reference.map((i) => m15[i].low));
    const signalIndex = indices.find((i) => {
      const bar = m15[i];
      const hour = brokerHour(bar.openTime);
      return hour >= rules.breakoutStartBrokerHour && hour < rules.breakoutEndBrokerHourExclusive &&
        bar.atr14 !== null && Number.isFinite(bar.atr14) && bar.atr14 > 0 &&
        (bar.close > high || bar.close < low);
    });
    if (signalIndex === undefined) continue;
    const next = m15[signalIndex + 1];
    const signal = m15[signalIndex];
    if (!next || brokerDateKey(next.openTime) !== key || next.openTime - signal.openTime !== M15_SECONDS) continue;
    // Selection uses only the closed signal and existence of a contiguous
    // next bar, not the later entry bar's price or simulated trade outcome.
    candidates.push({ signalBarOpenSeconds: signal.openTime, entryBarOpenSeconds: next.openTime });
  }
  return { completeReferenceDays, candidates };
}

function buildReadiness(data, helpers) {
  if (!data || !Array.isArray(data.observations)) throw new Error('Missing observation data');
  const candles = parseCandles(data.candles);
  const result = findCandidateEntries(candles, helpers);
  const byBucket = new Map();
  for (const row of data.observations) {
    const bucket = timestamp(row.bucketOpenTime);
    if (bucket === null) continue;
    const found = byBucket.get(bucket) || [];
    found.push(row);
    byBucket.set(bucket, found);
  }
  const coverage = { exactSamples: 0, laterSamples: 0, invalidOrAmbiguous: 0, noSample: 0 };
  for (const candidate of result.candidates) {
    const rows = byBucket.get(candidate.entryBarOpenSeconds) || [];
    if (rows.length === 0) { coverage.noSample++; continue; }
    if (rows.length !== 1) { coverage.invalidOrAmbiguous++; continue; }
    const row = rows[0];
    const observed = timestamp(row.observedAtMsc);
    const bid = number(row.bid), ask = number(row.ask), spread = number(row.spreadBps);
    const start = candidate.entryBarOpenSeconds * 1000;
    if (!Number.isSafeInteger(start + 900000) || observed === null || observed < start ||
        observed >= start + 900000 || bid === null || ask === null || spread === null ||
        bid <= 0 || ask <= bid || spread <= 0) {
      coverage.invalidOrAmbiguous++;
    } else if (observed === start) coverage.exactSamples++;
    else coverage.laterSamples++;
  }
  return {
    purpose: 'exploratory-candidate-timing-diagnostic-only',
    dataset: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', timeframe: 'PERIOD_M15' },
    registeredStrategy: false,
    selectedCandles: candles.length,
    completeReferenceDays: result.completeReferenceDays,
    candidateEntryBars: result.candidates.length,
    storedSampleCoverageAtCandidates: coverage,
    latestCandidates: result.candidates.slice(-3),
    limitation: 'Signal geometry is exploratory for GOLD, not the registered GOLD# study; trade validity was not evaluated. Times are raw broker labels; samples do not prove first ticks, complete history or executable fills. No performance was computed.',
  };
}

function checkReplayPlumbing(data, inspectQuoteWindow, replayTickWindow) {
  const report = inspectQuoteWindow(data);
  if (!report.passesQuoteSequenceChecks || data.ticks.length < 2) {
    throw new Error('Capture needs at least two valid, unambiguous quotes');
  }
  // This is deliberately a fake signal, used only to verify the data pathway.
  // It must never be presented as a real strategy decision.
  const decisionMs = data.ticks[0].timeMs;
  const deadline = data.request.throughMs;
  if (decisionMs >= deadline) throw new Error('Capture ends before a later entry quote can occur');
  // Distances are artificial and derived from the hypothetical entry quote,
  // not from any later price in the returned window.
  const distance = data.ticks[1].bid / 4;
  const common = {
    request: data.request, ticks: data.ticks, decisionMs, latencyMs: 0,
    entryDeadlineMs: deadline, exitHorizonMs: deadline,
    stopDistance: distance, targetDistance: distance,
  };
  const long = replayTickWindow({ ...common, direction: 'long' });
  const short = replayTickWindow({ ...common, direction: 'short' });
  if (!long.entry || !short.entry || long.entry.timeMs !== data.ticks[1].timeMs ||
      short.entry.timeMs !== data.ticks[1].timeMs ||
      long.entry.price !== data.ticks[1].ask || short.entry.price !== data.ticks[1].bid) {
    throw new Error('Replay did not select the expected next quote');
  }
  return {
    purpose: 'synthetic-signal-replay-plumbing-only',
    syntheticDecisionMs: decisionMs,
    nextReturnedQuoteMs: long.entry.timeMs,
    delayMs: long.entry.timeMs - decisionMs,
    longEntrySide: long.entry.quoteSide,
    shortEntrySide: short.entry.quoteSide,
    limitation: 'The decision is synthetic. No real signal, executable fill, strategy result or profitability was evaluated.',
  };
}

function main() {
  const repo = process.env.TA_REPO || path.join(os.homedir(), 'Desktop', 'trading-analyzer-recovered');
  const { buildFeatures } = require(path.join(repo, 'dist', 'analysis', 'indicators.js'));
  const { brokerHour } = require(path.join(repo, 'dist', 'analysis', 'backtest.js'));
  const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(repo, 'dist', 'analysis', 'session-breakout.js'));
  const raw = execFileSync('docker', [
    'exec', '-i', 'trading-analyzer-postgres-1', 'sh', '-c',
    'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
  ], { input: SQL, encoding: 'utf8', timeout: 30000, maxBuffer: 16 * 1024 * 1024 });
  const report = buildReadiness(JSON.parse(raw.trim()), {
    buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
  });
  if (process.argv[2]) {
    const file = process.argv[2];
    if (!file.endsWith('.json') || fs.statSync(file).size > 8 * 1024 * 1024) throw new Error('Invalid or oversized capture');
    const capture = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
    const { inspectQuoteWindow } = require(path.join(repo, 'src', 'analysis', 'inspect-research-quote-window.cjs'));
    const { replayTickWindow } = require(path.join(repo, 'src', 'analysis', 'research-tick-replay.cjs'));
    report.capturedWindowPlumbing = checkReplayPlumbing(capture, inspectQuoteWindow, replayTickWindow);
  }
  process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
}

if (require.main === module) {
  try { main(); }
  catch (error) { process.stderr.write(`Readiness check failed: ${error.message}\n`); process.exitCode = 1; }
}

module.exports = { SQL, parseCandles, findCandidateEntries, buildReadiness, checkReplayPlumbing };
