'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { SQL, replayCandidateHorizon } = require('../scripts/gold5-candidate-horizon-replay.cjs');

const first = Date.UTC(2026, 0, 5) / 1000;
const start = (first + 33 * 900) * 1000;
const rules = {
  referenceStartBrokerHour: 1, referenceEndBrokerHourExclusive: 8,
  breakoutStartBrokerHour: 8, breakoutEndBrokerHourExclusive: 17,
  expectedReferenceBars: 28, stopAtrFloor: 0.75, rewardRisk: 1.5, maxHoldingBars: 20,
};
const helpers = {
  buildFeatures: rows => rows.map(row => ({ ...row, atr14: 1 })),
  brokerHour: time => new Date(time * 1000).getUTCHours(),
  brokerDateKey: time => new Date(time * 1000).toISOString().slice(0, 10),
  isCompleteReferenceSession(candles, indices) {
    return indices.length === 28 && indices.every((index, i) =>
      i === 0 || candles[index].openTime - candles[indices[i - 1]].openTime === 900);
  },
  rules,
};
function data(short = false) {
  const rows = [];
  for (let i = 0; i < 96; i++) {
    const signal = i === 32;
    const captured = i >= 33 && i < 53;
    rows.push({ openTime: first + i * 900, open: 100,
      high: signal && !short ? 103 : captured ? 102 : 101,
      low: signal && short ? 97 : captured ? 98 : 99,
      close: signal ? (short ? 98 : 102) : 100, tickVolume: 10 });
  }
  return { candles: rows };
}
function capture(mode = 'none') {
  const chunks = Array.from({ length: 20 }, (_, i) => {
    const fromMs = start + i * 900000;
    const ticks = [ { timeMs: fromMs + 88, bid: 100, ask: 100.2, flags: 6 },
      { timeMs: fromMs + 1088, bid: 100, ask: 100.2, flags: 2 },
      { timeMs: fromMs + 1137, bid: 100.1, ask: 100.3, flags: 2 } ];
    if (i === 0 && mode === 'short-stop') ticks.push({ timeMs: fromMs + 4000, bid: 100.8, ask: 101, flags: 6 });
    if (i === 0 && mode === 'short-target') ticks.push({ timeMs: fromMs + 4000, bid: 98.2, ask: 98.4, flags: 6 });
    if (i === 0 && mode === 'long-target') ticks.push({ timeMs: fromMs + 4000, bid: 101.6, ask: 101.8, flags: 6 });
    return { fromMs, throughMs: fromMs + 899999, copyError: 0, tickCount: ticks.length, ticks };
  });
  return { format: 'mt5-raw-quote-horizon-v1',
    request: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', recordsKind: 'raw-quote-updates',
      copyMode: 'COPY_TICKS_INFO', error: 0, fromMs: start, throughMs: start + 20 * 900000 - 1 },
    metadata: { barOpenMs: start, barOpenPrice: 100, chartPriceBasis: 'bid', barCount: 20,
      barOpenLabelsMs: chunks.map(chunk => chunk.fromMs) },
    chunks, summary: { tickCount: chunks.reduce((sum, chunk) => sum + chunk.tickCount, 0), sameTimestampPairs: 0, replayIneligibleQuotes: 0 } };
}
function previous(horizon) {
  const ticks = horizon.chunks[0].ticks.map(tick => ({ ...tick }));
  return { format: 'mt5-raw-quote-window-v1', request: { ...horizon.request, throughMs: start + 29999 },
    metadata: { barOpenMs: start, barOpenPrice: 100, chartPriceBasis: 'bid', tickCount: ticks.length,
      sameTimestampPairs: 0, replayIneligibleQuotes: 0 }, ticks };
}

test('short stop triggers on ask and reports a hypothetical quote, not P&L', () => {
  const h = capture('short-stop');
  const result = replayCandidateHorizon(data(true), h, previous(h), helpers);
  assert.equal(result.direction, 'short'); assert.equal(result.outcome, 'stop-trigger-observed');
  assert.deepEqual(result.hypotheticalEntry, { timeMs: start + 1137, price: 100.1, quoteSide: 'bid' });
  assert.deepEqual(result.triggerQuote, { timeMs: start + 4000, price: 101, quoteSide: 'ask' });
  assert.equal(result.stopPrice, 100.85); assert.equal(result.targetPrice, 98.975);
  assert.equal(result.assumptions.entryLatencyMs, 1000);
  assert.equal(result.registeredStrategy, false); assert.match(result.limitation, /not a live trade/);
  assert.ok(!Object.keys(result).some(k => /profit|pnl|netR/i.test(k)));
});

test('short target and long target use the correct exit quote sides', () => {
  let h = capture('short-target'); let result = replayCandidateHorizon(data(true), h, previous(h), helpers);
  assert.equal(result.outcome, 'target-trigger-observed'); assert.equal(result.triggerQuote.quoteSide, 'ask');
  h = capture('long-target'); result = replayCandidateHorizon(data(false), h, previous(h), helpers);
  assert.equal(result.outcome, 'target-trigger-observed'); assert.equal(result.hypotheticalEntry.quoteSide, 'ask');
  assert.equal(result.triggerQuote.quoteSide, 'bid');
});

test('a spread larger than the stop can trigger at the entry quote', () => {
  const h = capture();
  const r = replayCandidateHorizon(data(true), h, previous(h), { ...helpers, buildFeatures: rows => rows.map(row => ({ ...row, atr14: 0.1 })) });
  assert.equal(r.outcome, 'stop-trigger-observed');
  assert.equal(r.triggerQuote.timeMs, r.hypotheticalEntry.timeMs);
});

test('leaves a position unresolved when no stop or target is observed', () => {
  const h = capture(); const result = replayCandidateHorizon(data(true), h, previous(h), helpers);
  assert.equal(result.outcome, 'unresolved-at-horizon'); assert.equal(result.triggerQuote, null);
  assert.equal(result.assumptions.timeoutExitMode, 'not-modeled');
});

test('changes to candles after the horizon cannot change the earlier signal or risk levels', () => {
  const h = capture('short-stop'), a = data(true), b = data(true);
  b.candles[70].high = 1000;
  const left = replayCandidateHorizon(a, h, previous(h), helpers);
  const right = replayCandidateHorizon(b, h, previous(h), helpers);
  assert.equal(left.direction, right.direction);
  assert.equal(left.stopPrice, right.stopPrice);
  assert.equal(left.targetPrice, right.targetPrice);
  assert.equal(left.outcome, right.outcome);
});

test('rejects differences between overlapping captures', () => {
  const h = capture(); const p = previous(h); p.ticks[1].ask = 100.4;
  assert.throws(() => replayCandidateHorizon(data(true), h, p, helpers), /differ within their overlap/);
});

test('rejects bad identity, provider error and ambiguous quote sequences', () => {
  let h = capture(); h.request.server = 'XMGlobal-MT5 9';
  assert.throws(() => replayCandidateHorizon(data(true), h, previous(h), helpers), /identity/);
  h = capture(); h.chunks[4].copyError = 4403;
  assert.throws(() => replayCandidateHorizon(data(true), h, previous(h), helpers), /incomplete/);
  h = capture(); h.chunks[4].ticks[1].timeMs = h.chunks[4].ticks[0].timeMs; h.summary.sameTimestampPairs = 1;
  assert.throws(() => replayCandidateHorizon(data(true), h, previous(h), helpers), /cannot be aligned/);
});

test('rejects a missing or inconsistent stored horizon candle', () => {
  const h = capture('short-stop'); let d = data(true); d.candles.splice(40, 1);
  assert.throws(() => replayCandidateHorizon(d, h, previous(h), helpers), /missing for horizon bar/);
  d = data(true); d.candles[34].open = 100.5;
  assert.throws(() => replayCandidateHorizon(d, h, previous(h), helpers), /disagrees with stored open/);
  d = data(true); d.candles[33].high = 100.5;
  assert.throws(() => replayCandidateHorizon(d, h, previous(h), helpers), /outside the stored candle/);
});

test('rejects a missing earlier entry and mismatched rule horizon', () => {
  const h = capture(); h.chunks[0].ticks.pop(); h.chunks[0].tickCount--; h.summary.tickCount--;
  assert.throws(() => replayCandidateHorizon(data(true), h, previous(h), helpers), /No hypothetical entry/);
  const h2 = capture();
  assert.throws(() => replayCandidateHorizon(data(true), h2, previous(h2), { ...helpers, rules: { ...rules, maxHoldingBars: 19 } }), /does not match/);
});

test('database request is read-only and scoped to server 5 GOLD', () => {
  assert.match(SQL, /BEGIN READ ONLY/); assert.match(SQL, /XMGlobal-MT5 5/);
  assert.doesNotMatch(SQL, /\b(?:INSERT|UPDATE|DELETE|DROP|ALTER)\b/i);
});

const dist = process.env.TA_RESEARCH_DIST || path.join(__dirname, '..', 'dist', 'analysis');
const hasBuiltRules = ['session-breakout.js', 'indicators.js', 'backtest.js'].every(name => fs.existsSync(path.join(dist, name)));
test('integrates with built project indicators and rule helpers', { skip: !hasBuiltRules }, () => {
  const { buildFeatures } = require(path.join(dist, 'indicators.js'));
  const { brokerHour } = require(path.join(dist, 'backtest.js'));
  const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(dist, 'session-breakout.js'));
  const h = capture('short-stop');
  const built = {
    buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
  };
  const result = replayCandidateHorizon(data(true), h, previous(h), built);
  assert.equal(result.direction, 'short');
  assert.equal(result.hypotheticalEntry.timeMs, start + 1137);
  assert.ok(['stop-trigger-observed', 'target-trigger-observed', 'unresolved-at-horizon'].includes(result.outcome));
  const changed = data(true); changed.candles[70].high = 1000;
  const repeat = replayCandidateHorizon(changed, h, previous(h), built);
  assert.equal(repeat.stopPrice, result.stopPrice);
  assert.equal(repeat.targetPrice, result.targetPrice);
  assert.equal(repeat.outcome, result.outcome);
});

test('CLI validates two captures and queries only the read-only mocked database', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gold5-horizon-replay-'));
  try {
    const analysis = path.join(root, 'dist', 'analysis'); fs.mkdirSync(analysis, { recursive: true });
    fs.writeFileSync(path.join(analysis, 'indicators.js'), `exports.buildFeatures = ${helpers.buildFeatures.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'backtest.js'), `exports.brokerHour = ${helpers.brokerHour.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'session-breakout.js'), `
      exports.brokerDateKey = ${helpers.brokerDateKey.toString()};
      exports.isCompleteReferenceSession = ${helpers.isCompleteReferenceSession.toString().replace(/^isCompleteReferenceSession/, 'function')};
      exports.GOLD_SESSION_BREAKOUT_RULES = ${JSON.stringify(rules)};\n`);
    const h = capture('short-stop'), db = path.join(root, 'db.json'), hp = path.join(root, 'h.json'), wp = path.join(root, 'w.json');
    fs.writeFileSync(db, JSON.stringify(data(true))); fs.writeFileSync(hp, JSON.stringify(h)); fs.writeFileSync(wp, JSON.stringify(previous(h)));
    const preload = path.join(root, 'mock.cjs');
    fs.writeFileSync(preload, `const fs=require('node:fs'); const cp=require('node:child_process');
      cp.execFileSync=(command,args,options)=>{ if(command!=='docker'||!options.input.includes('BEGIN READ ONLY')||/\\b(?:INSERT|UPDATE|DELETE|DROP)\\b/i.test(options.input)) throw Error('unsafe query'); return fs.readFileSync(${JSON.stringify(db)},'utf8'); };`);
    const cli = path.join(__dirname, '..', 'scripts', 'gold5-candidate-horizon-replay.cjs');
    const output = JSON.parse(execFileSync(process.execPath, ['-r', preload, cli, hp, wp],
      { encoding: 'utf8', env: { ...process.env, TA_REPO: root } }));
    assert.equal(output.outcome, 'stop-trigger-observed'); assert.equal(output.earlierWindowMatches, true);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});
