'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { parseTargets, scanCaptures, shortWindowFromHorizon, replayBatch } = require('../scripts/gold5-multi-candidate-replay.cjs');
const { inspectQuoteWindow } = require('../src/analysis/inspect-research-quote-window.cjs');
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

function workspace() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gold5-multi-'));
  const files = path.join(root, 'terminal', 'MQL5', 'Files'); fs.mkdirSync(files, { recursive: true });
  return { root, files, cleanup: () => fs.rmSync(root, { recursive: true, force: true }) };
}
function write(file, object) { fs.writeFileSync(file, JSON.stringify(object)); }
function name(kind, candidate, suffix) { return `gold-quote-${kind}-${candidate}-${suffix}.json`; }
const candidate = start / 1000;

test('validates distinct, aligned and bounded candidate selections', () => {
  assert.deepEqual(parseTargets([String(candidate)]), [candidate]);
  for (const values of [[], ['oops'], [String(candidate + 1)], [String(candidate), String(candidate)], Array(6).fill(String(candidate))]) {
    assert.throws(() => parseTargets(values));
  }
});

test('derives only the overlapping 30-second reference from a second full capture', () => {
  const h = capture('short-stop'); const w = shortWindowFromHorizon(h);
  assert.equal(w.request.throughMs, start + 29999);
  assert.deepEqual(w.ticks, h.chunks[0].ticks);
  assert.equal(inspectQuoteWindow(w).passesQuoteSequenceChecks, true);
  const bad = capture(); bad.request.error = 4403;
  assert.throws(() => shortWindowFromHorizon(bad), /provider error/);
});

test('discovers only finalized target files under MQL5/Files and reports partial files', () => {
  const w = workspace();
  try {
    write(path.join(w.files, name('horizon', candidate, 'a')), capture());
    write(path.join(w.files, name('window', candidate, 'b')), previous(capture()));
    fs.writeFileSync(path.join(w.files, `gold-quote-horizon-${candidate}-c.partial`), 'partial');
    write(path.join(w.root, name('horizon', candidate, 'elsewhere')), capture());
    fs.symlinkSync(path.join(w.files, name('horizon', candidate, 'a')), path.join(w.files, name('horizon', candidate, 'link')));
    const found = scanCaptures(w.root, [candidate]).get(candidate);
    assert.equal(found.horizons.length, 1); assert.equal(found.windows.length, 1); assert.equal(found.partialFiles, 1);
  } finally { w.cleanup(); }
});

test('replays a selected candidate using a full horizon and an earlier short window', () => {
  const w = workspace();
  try {
    const h = capture('short-stop');
    write(path.join(w.files, name('horizon', candidate, 'a')), h);
    write(path.join(w.files, name('window', candidate, 'b')), previous(h));
    const groups = scanCaptures(w.root, [candidate, candidate + 900]);
    const results = replayBatch(groups, [candidate, candidate + 900], data(true), helpers);
    assert.equal(results[0].status, 'replayed'); assert.equal(results[0].outcome, 'stop-trigger-observed');
    assert.equal(results[0].comparisonType, 'earlier-window-file');
    assert.equal(results[1].status, 'missing-capture-pair');
  } finally { w.cleanup(); }
});

test('replays two distinct full-horizon files using their first 30 seconds for comparison', () => {
  const w = workspace();
  try {
    const h = capture('short-target');
    write(path.join(w.files, name('horizon', candidate, 'a')), h);
    write(path.join(w.files, name('horizon', candidate, 'b')), h);
    const result = replayBatch(scanCaptures(w.root, [candidate]), [candidate], data(true), helpers)[0];
    assert.equal(result.status, 'replayed'); assert.equal(result.outcome, 'target-trigger-observed');
    assert.equal(result.comparisonType, 'second-horizon-file');
  } finally { w.cleanup(); }
});

test('rejects two hard links to the same file rather than treating them as separate captures', () => {
  const w = workspace();
  try {
    const a = path.join(w.files, name('horizon', candidate, 'a'));
    const b = path.join(w.files, name('horizon', candidate, 'b'));
    write(a, capture()); fs.linkSync(a, b);
    const result = replayBatch(scanCaptures(w.root, [candidate]), [candidate], data(true), helpers)[0];
    assert.equal(result.status, 'replay-rejected'); assert.match(result.reason, /same file/);
  } finally { w.cleanup(); }
});

test('reports a disagreement or wrong identity rather than suppressing the candidate', () => {
  const w = workspace();
  try {
    const h = capture(); const p = previous(h); p.ticks[0].ask = 100.8;
    write(path.join(w.files, name('horizon', candidate, 'a')), h);
    write(path.join(w.files, name('window', candidate, 'b')), p);
    let result = replayBatch(scanCaptures(w.root, [candidate]), [candidate], data(true), helpers)[0];
    assert.equal(result.status, 'replay-rejected'); assert.match(result.reason, /differ/);
    h.request.server = 'XMGlobal-MT5 9'; write(path.join(w.files, name('horizon', candidate, 'a')), h);
    result = replayBatch(scanCaptures(w.root, [candidate]), [candidate], data(true), helpers)[0];
    assert.equal(result.status, 'replay-rejected'); assert.match(result.reason, /identity/);
  } finally { w.cleanup(); }
});

test('CLI reports missing selected candidates without needing a database', () => {
  const w = workspace();
  try {
    const cli = path.join(__dirname, '../scripts/gold5-multi-candidate-replay.cjs');
    const preload = path.join(w.root, 'no-docker.cjs');
    fs.writeFileSync(preload, `require('node:child_process').execFileSync=()=>{throw Error('unexpected database access')}`);
    const output = JSON.parse(execFileSync(process.execPath, ['-r', preload, cli, w.root, String(candidate)], { encoding: 'utf8' }));
    assert.equal(output.selectedCandidates, 1); assert.equal(output.candidates[0].status, 'missing-capture-pair');
    assert.equal(output.registeredStrategy, false);
  } finally { w.cleanup(); }
});

test('CLI queries the scoped database read-only and keeps missing candidates visible', () => {
  const w = workspace();
  try {
    const h = capture('short-stop'); write(path.join(w.files, name('horizon', candidate, 'a')), h);
    write(path.join(w.files, name('horizon', candidate, 'b')), h);
    const analysis = path.join(w.root, 'dist', 'analysis'); fs.mkdirSync(analysis, { recursive: true });
    fs.writeFileSync(path.join(analysis, 'indicators.js'), `exports.buildFeatures = ${helpers.buildFeatures.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'backtest.js'), `exports.brokerHour = ${helpers.brokerHour.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'session-breakout.js'), `
      exports.brokerDateKey = ${helpers.brokerDateKey.toString()};
      exports.isCompleteReferenceSession = ${helpers.isCompleteReferenceSession.toString().replace(/^isCompleteReferenceSession/, 'function')};
      exports.GOLD_SESSION_BREAKOUT_RULES = ${JSON.stringify(rules)};\n`);
    const db = path.join(w.root, 'db.json'); write(db, data(true));
    const preload = path.join(w.root, 'mock.cjs');
    fs.writeFileSync(preload, `const fs=require('node:fs'); const cp=require('node:child_process');
      cp.execFileSync=(command,args,options)=>{ if(command!=='docker'||!options.input.includes('BEGIN READ ONLY')||!options.input.includes('XMGlobal-MT5 5')||/\\b(?:INSERT|UPDATE|DELETE|DROP)\\b/i.test(options.input)) throw Error('unsafe query'); return fs.readFileSync(${JSON.stringify(db)},'utf8'); };`);
    const cli = path.join(__dirname, '../scripts/gold5-multi-candidate-replay.cjs');
    const output = JSON.parse(execFileSync(process.execPath, ['-r', preload, cli, w.root, String(candidate), String(candidate + 900)],
      { encoding: 'utf8', env: { ...process.env, TA_REPO: w.root } }));
    assert.equal(output.selectedCandidates, 2); assert.equal(output.candidates[0].status, 'replayed');
    assert.equal(output.candidates[1].status, 'missing-capture-pair');
    assert.match(output.limitation, /not a profitability result/);
  } finally { w.cleanup(); }
});
