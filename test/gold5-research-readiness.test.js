'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { parseCandles, findCandidateEntries, buildReadiness, checkReplayPlumbing, SQL } =
  require('../scripts/gold5-research-readiness.cjs');
const { inspectQuoteWindow } = require('../src/analysis/inspect-research-quote-window.cjs');
const { replayTickWindow } = require('../src/analysis/research-tick-replay.cjs');

const first = Date.UTC(2026, 0, 5) / 1000;
const rules = {
  referenceStartBrokerHour: 1, referenceEndBrokerHourExclusive: 8,
  breakoutStartBrokerHour: 8, breakoutEndBrokerHourExclusive: 17,
  expectedReferenceBars: 28, stopAtrFloor: 0.75,
};
const helpers = {
  buildFeatures: (candles) => candles.map((row) => ({ ...row, atr14: 1 })),
  brokerHour: (time) => new Date(time * 1000).getUTCHours(),
  brokerDateKey: (time) => new Date(time * 1000).toISOString().slice(0, 10),
  isCompleteReferenceSession(candles, indices) {
    return indices.length === 28 && indices.every((index, i) =>
      i === 0 || candles[index].openTime - candles[indices[i - 1]].openTime === 900);
  },
  rules,
};

function candles(days = 3) {
  const result = [];
  for (let day = 0; day < days; day++) {
    for (let bar = 0; bar < 96; bar++) {
      const signal = bar === 32;
      result.push({ openTime: first + day * 86400 + bar * 900,
        open: 100, high: signal ? 103 : 101, low: 99, close: signal ? 102 : 100, tickVolume: 10 });
    }
  }
  return result;
}

function capture() {
  return {
    format: 'mt5-raw-quote-window-v1',
    request: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', recordsKind: 'raw-quote-updates',
      copyMode: 'COPY_TICKS_INFO', error: 0, fromMs: 1800000, throughMs: 1829999 },
    metadata: { barOpenMs: 1800000, barOpenPrice: 3600, chartPriceBasis: 'bid', tickCount: 2,
      sameTimestampPairs: 0, replayIneligibleQuotes: 0 },
    ticks: [{ timeMs: 1800088, bid: 3600, ask: 3600.5, flags: 6 },
      { timeMs: 1800200, bid: 3600.1, ask: 3600.6, flags: 2 }],
  };
}

test('finds the first qualifying bar per complete day without mixing symbol identities', () => {
  const found = findCandidateEntries(parseCandles(candles()), helpers);
  assert.equal(found.completeReferenceDays, 3);
  assert.deepEqual(found.candidates.map((row) => row.entryBarOpenSeconds),
    [0, 1, 2].map((day) => first + day * 86400 + 33 * 900));
  const report = buildReadiness({ candles: candles(), observations: [] }, helpers);
  assert.equal(report.dataset.symbol, 'GOLD');
  assert.equal(report.dataset.server, 'XMGlobal-MT5 5');
  assert.equal(report.registeredStrategy, false);
  assert.equal(report.storedSampleCoverageAtCandidates.noSample, 3);
});

test('reports exact, later, ambiguous and missing sample coverage without returns', () => {
  const candidate = findCandidateEntries(parseCandles(candles(4)), helpers).candidates;
  const sample = (entry, delay) => ({ bucketOpenTime: entry, observedAtMsc: entry * 1000 + delay,
    bid: 100, ask: 100.1, spreadBps: 10 });
  const rows = [sample(candidate[0].entryBarOpenSeconds, 0), sample(candidate[1].entryBarOpenSeconds, 292),
    sample(candidate[2].entryBarOpenSeconds, 2), sample(candidate[2].entryBarOpenSeconds, 5)];
  const report = buildReadiness({ candles: candles(4), observations: rows }, helpers);
  assert.deepEqual(report.storedSampleCoverageAtCandidates,
    { exactSamples: 1, laterSamples: 1, invalidOrAmbiguous: 1, noSample: 1 });
  assert.equal(report.candidateEntryBars, 4);
  assert.ok(!Object.keys(report).some((key) => /^(profit|pnl|netR)$/i.test(key)));
});

test('skips incomplete reference sessions and entries missing their following bar', () => {
  const missingReference = candles(2).filter((row) => row.openTime !== first + 4 * 3600);
  assert.equal(findCandidateEntries(parseCandles(missingReference), helpers).candidates.length, 1);
  const missingEntry = candles(1).filter((row) => row.openTime !== first + 33 * 900);
  assert.equal(findCandidateEntries(parseCandles(missingEntry), helpers).candidates.length, 0);
});

test('a wick or a close exactly on the reference boundary is not a breakout', () => {
  const rows = candles(1);
  rows[32].close = 101; // high is above the reference, but the close is equal.
  assert.equal(findCandidateEntries(parseCandles(rows), helpers).candidates.length, 0);
});

test('candidate selection does not inspect the future entry price', () => {
  const features = candles(1).map((row) => ({ ...row, atr14: 1 }));
  Object.defineProperty(features[33], 'open', { get() { throw new Error('future price used'); } });
  const result = findCandidateEntries([], { ...helpers, buildFeatures: () => features });
  assert.equal(result.candidates.length, 1);
});

test('invalid timestamps and candle prices fail closed', () => {
  let data = candles(1); data[2].openTime = data[1].openTime;
  assert.throws(() => parseCandles(data), /invalid/);
  data = candles(1); data[0].high = 1;
  assert.throws(() => parseCandles(data), /invalid/);
});

test('real capture plumbing uses a synthetic decision and both quote sides without strategy output', () => {
  const result = checkReplayPlumbing(capture(), inspectQuoteWindow, replayTickWindow);
  assert.equal(result.purpose, 'synthetic-signal-replay-plumbing-only');
  assert.equal(result.delayMs, 112);
  assert.equal(result.longEntrySide, 'ask');
  assert.equal(result.shortEntrySide, 'bid');
  assert.match(result.limitation, /No real signal/);
  assert.ok(!Object.keys(result).some((key) => /^(profit|pnl|netR|status)$/i.test(key)));
});

test('plumbing refuses too few or ambiguous captured ticks', () => {
  let data = capture(); data.ticks.pop(); data.metadata.tickCount = 1;
  assert.throws(() => checkReplayPlumbing(data, inspectQuoteWindow, replayTickWindow), /at least two/);
  data = capture(); data.ticks[1].timeMs = data.ticks[0].timeMs; data.metadata.sameTimestampPairs = 1;
  assert.throws(() => checkReplayPlumbing(data, inspectQuoteWindow, replayTickWindow), /unambiguous/);
});

test('database request is read-only and scoped to server 5 GOLD', () => {
  assert.match(SQL, /BEGIN READ ONLY/i);
  assert.match(SQL, /XMGlobal-MT5 5/);
  assert.match(SQL, /'GOLD'/);
  assert.doesNotMatch(SQL, /\b(?:INSERT|UPDATE|DELETE|ALTER|DROP|TRUNCATE)\b/i);
  assert.doesNotMatch(SQL, /GOLD#/);
});

const dist = process.env.TA_RESEARCH_DIST || path.join(__dirname, '..', 'dist', 'analysis');
const hasBuiltRules = fs.existsSync(path.join(dist, 'session-breakout.js')) &&
  fs.existsSync(path.join(dist, 'indicators.js')) && fs.existsSync(path.join(dist, 'backtest.js'));
test('candidate timestamps agree with the existing GOLD# rule geometry on synthetic data', { skip: !hasBuiltRules }, () => {
  const { buildFeatures } = require(path.join(dist, 'indicators.js'));
  const { brokerHour } = require(path.join(dist, 'backtest.js'));
  const { runGoldSessionBreakoutBacktest, brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(dist, 'session-breakout.js'));
  const data = candles(6);
  const expected = runGoldSessionBreakoutBacktest({
    symbol: 'GOLD#', m15: data,
    config: { costModel: 'historical-spread', costBps: 0, minimumSpreadMatchPercent: 95,
      trainFraction: 0.7, riskPerTradePercent: 1 },
    costResolver: () => ({ costBps: 0, source: 'fixed' }),
  }).trades.map((row) => row.entryTime);
  const actual = findCandidateEntries(parseCandles(data), {
    buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
  }).candidates.map((row) => row.entryBarOpenSeconds);
  assert.deepEqual(actual, expected);
  assert.equal(actual.length, 6);
});

test('CLI combines a read-only mocked query with a synthetic quote plumbing check', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gold5-readiness-'));
  try {
    const analysis = path.join(root, 'dist', 'analysis');
    const source = path.join(root, 'src', 'analysis');
    fs.mkdirSync(analysis, { recursive: true }); fs.mkdirSync(source, { recursive: true });
    fs.writeFileSync(path.join(analysis, 'indicators.js'), `exports.buildFeatures = ${helpers.buildFeatures.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'backtest.js'), `exports.brokerHour = ${helpers.brokerHour.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'session-breakout.js'), `
      exports.brokerDateKey = ${helpers.brokerDateKey.toString()};
      exports.isCompleteReferenceSession = ${helpers.isCompleteReferenceSession.toString().replace(/^isCompleteReferenceSession/, 'function')};
      exports.GOLD_SESSION_BREAKOUT_RULES = ${JSON.stringify(rules)};\n`);
    for (const file of ['inspect-research-quote-window.cjs', 'research-tick-replay.cjs']) {
      fs.copyFileSync(path.join(__dirname, '..', 'src', 'analysis', file), path.join(source, file));
    }
    const db = path.join(root, 'db.json');
    const file = path.join(root, 'capture.json');
    fs.writeFileSync(db, JSON.stringify({ candles: candles(3), observations: [] }));
    fs.writeFileSync(file, JSON.stringify(capture()));
    const preload = path.join(root, 'mock.cjs');
    fs.writeFileSync(preload, `
      const fs = require('node:fs'); const cp = require('node:child_process');
      cp.execFileSync = (command, args, options) => {
        if (command !== 'docker' || !options.input.includes('BEGIN READ ONLY') || /\\b(?:INSERT|UPDATE|DELETE|DROP)\\b/i.test(options.input)) throw Error('unsafe query');
        return fs.readFileSync(${JSON.stringify(db)}, 'utf8');
      };\n`);
    const cli = path.join(__dirname, '..', 'scripts', 'gold5-research-readiness.cjs');
    const output = JSON.parse(execFileSync(process.execPath, ['-r', preload, cli, file],
      { encoding: 'utf8', env: { ...process.env, TA_REPO: root } }));
    assert.equal(output.candidateEntryBars, 3);
    assert.equal(output.capturedWindowPlumbing.delayMs, 112);
    assert.equal(output.registeredStrategy, false);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});
