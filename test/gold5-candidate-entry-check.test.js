'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { checkCandidateEntry, ASSUMED_LATENCY_MS } = require('../scripts/gold5-candidate-entry-check.cjs');

const first = Date.UTC(2026, 0, 5) / 1000;
const rules = {
  referenceStartBrokerHour: 1, referenceEndBrokerHourExclusive: 8,
  breakoutStartBrokerHour: 8, breakoutEndBrokerHourExclusive: 17,
  expectedReferenceBars: 28, stopAtrFloor: 0.75, rewardRisk: 1.5,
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

function data(short = false) {
  const rows = [];
  for (let bar = 0; bar < 96; bar++) {
    const signal = bar === 32;
    rows.push({ openTime: first + bar * 900, open: 100,
      high: signal && !short ? 103 : 101,
      low: signal && short ? 97 : 99,
      close: signal ? (short ? 98 : 102) : 100, tickVolume: 10 });
  }
  return { candles: rows, observations: [] };
}

function capture() {
  const start = (first + 33 * 900) * 1000;
  return {
    format: 'mt5-raw-quote-window-v1',
    request: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', recordsKind: 'raw-quote-updates',
      copyMode: 'COPY_TICKS_INFO', error: 0, fromMs: start, throughMs: start + 29999 },
    metadata: { barOpenMs: start, barOpenPrice: 100, chartPriceBasis: 'bid', tickCount: 3,
      sameTimestampPairs: 0, replayIneligibleQuotes: 0 },
    ticks: [{ timeMs: start + 292, bid: 100, ask: 100.2, flags: 6 },
      { timeMs: start + 1292, bid: 100, ask: 100.2, flags: 2 },
      { timeMs: start + 1392, bid: 100.1, ask: 100.3, flags: 2 }],
  };
}

test('matches a historical long candidate and selects the ask after assumed latency', () => {
  const result = checkCandidateEntry(data(), capture(), helpers);
  assert.equal(ASSUMED_LATENCY_MS, 1000);
  assert.equal(result.historicalCandidateDirection, 'long');
  assert.equal(result.result, 'hypothetical-entry-quote-found');
  assert.equal(result.entryQuote.side, 'ask');
  assert.equal(result.entryQuote.delayAfterAssumedSignalMs, 1100);
  assert.equal(result.laterExitQuotesEvaluated, false);
  assert.equal(result.registeredStrategy, false);
  assert.match(result.limitation, /not proof/);
  assert.ok(!Object.keys(result).some((key) => /profit|pnl|netR/i.test(key)));
});

test('a historical short candidate selects the bid after assumed latency', () => {
  const result = checkCandidateEntry(data(true), capture(), helpers);
  assert.equal(result.historicalCandidateDirection, 'short');
  assert.equal(result.entryQuote.side, 'bid');
  assert.equal(result.entryQuote.delayAfterAssumedSignalMs, 1100);
});

test('no quote strictly after the assumed latency produces no hypothetical entry', () => {
  const file = capture();
  file.ticks.pop(); file.metadata.tickCount = 2;
  const result = checkCandidateEntry(data(), file, helpers);
  assert.equal(result.result, 'no-later-quote-in-captured-window');
  assert.equal(result.entryQuote, null);
});

test('refuses a capture that is not the actual selected entry bar', () => {
  const file = capture();
  file.metadata.barOpenMs += 900000; file.request.fromMs += 900000; file.request.throughMs += 900000;
  for (const tick of file.ticks) tick.timeMs += 900000;
  assert.throws(() => checkCandidateEntry(data(), file, helpers), /does not match one selected/);
});

test('refuses mismatched candle prices, non-bid charts and ambiguous quotes', () => {
  let file = capture(); file.metadata.barOpenPrice = 99;
  assert.throws(() => checkCandidateEntry(data(), file, helpers), /cannot be aligned/);
  file = capture(); file.metadata.chartPriceBasis = 'last';
  assert.throws(() => checkCandidateEntry(data(), file, helpers), /cannot be aligned/);
  file = capture(); file.ticks[2].timeMs = file.ticks[1].timeMs; file.metadata.sameTimestampPairs = 1;
  assert.throws(() => checkCandidateEntry(data(), file, helpers), /ambiguous quotes/);
  file = capture(); const changed = data(); changed.candles[33].open = 100.5;
  assert.throws(() => checkCandidateEntry(changed, file, helpers), /prices or timestamps do not agree/);
});

test('refuses provider errors and other broker identities', () => {
  let file = capture(); file.request.error = 4403;
  assert.throws(() => checkCandidateEntry(data(), file, helpers), /provider error/);
  file = capture(); file.request.server = 'XMGlobal-MT5 9';
  assert.throws(() => checkCandidateEntry(data(), file, helpers), /identity/);
});

const dist = process.env.TA_RESEARCH_DIST || path.join(__dirname, '..', 'dist', 'analysis');
const hasBuiltRules = fs.existsSync(path.join(dist, 'session-breakout.js')) &&
  fs.existsSync(path.join(dist, 'indicators.js')) && fs.existsSync(path.join(dist, 'backtest.js'));
test('uses the real built indicator and rule helpers on a synthetic historical candidate', { skip: !hasBuiltRules }, () => {
  const { buildFeatures } = require(path.join(dist, 'indicators.js'));
  const { brokerHour } = require(path.join(dist, 'backtest.js'));
  const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(dist, 'session-breakout.js'));
  const result = checkCandidateEntry(data(), capture(), {
    buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
  });
  assert.equal(result.result, 'hypothetical-entry-quote-found');
  assert.equal(result.entryQuote.side, 'ask');
});

test('CLI uses a read-only mocked database and reports no performance', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gold5-entry-check-'));
  try {
    const analysis = path.join(root, 'dist', 'analysis');
    fs.mkdirSync(analysis, { recursive: true });
    fs.writeFileSync(path.join(analysis, 'indicators.js'), `exports.buildFeatures = ${helpers.buildFeatures.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'backtest.js'), `exports.brokerHour = ${helpers.brokerHour.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'session-breakout.js'), `
      exports.brokerDateKey = ${helpers.brokerDateKey.toString()};
      exports.isCompleteReferenceSession = ${helpers.isCompleteReferenceSession.toString().replace(/^isCompleteReferenceSession/, 'function')};
      exports.GOLD_SESSION_BREAKOUT_RULES = ${JSON.stringify(rules)};\n`);
    const db = path.join(root, 'db.json'); const file = path.join(root, 'capture.json');
    fs.writeFileSync(db, JSON.stringify(data())); fs.writeFileSync(file, JSON.stringify(capture()));
    const preload = path.join(root, 'mock.cjs');
    fs.writeFileSync(preload, `
      const fs = require('node:fs'); const cp = require('node:child_process');
      cp.execFileSync = (command, args, options) => {
        if (command !== 'docker' || !options.input.includes('BEGIN READ ONLY') || /\\b(?:INSERT|UPDATE|DELETE|DROP)\\b/i.test(options.input)) throw Error('unsafe query');
        return fs.readFileSync(${JSON.stringify(db)}, 'utf8');
      };\n`);
    const cli = path.join(__dirname, '..', 'scripts', 'gold5-candidate-entry-check.cjs');
    const output = JSON.parse(execFileSync(process.execPath, ['-r', preload, cli, file],
      { encoding: 'utf8', env: { ...process.env, TA_REPO: root } }));
    assert.equal(output.result, 'hypothetical-entry-quote-found');
    assert.equal(output.laterExitQuotesEvaluated, false);
    assert.equal(output.registeredStrategy, false);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});
