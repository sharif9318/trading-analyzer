'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync, spawnSync } = require('node:child_process');
const { DATASET, MODEL_FILES, createPlan, validatePlan, planBatch, verifyModel } = require('../scripts/gold5-research-plan.cjs');

const first = Date.UTC(2026, 0, 5) / 1000;
const rules = { referenceStartBrokerHour: 1, referenceEndBrokerHourExclusive: 8,
  breakoutStartBrokerHour: 8, breakoutEndBrokerHourExclusive: 17,
  expectedReferenceBars: 28, stopAtrFloor: 0.75, rewardRisk: 1.5, maxHoldingBars: 20 };
const helpers = {
  buildFeatures: rows => rows.map(row => ({ ...row, atr14: 1 })),
  brokerHour: time => new Date(time * 1000).getUTCHours(),
  brokerDateKey: time => new Date(time * 1000).toISOString().slice(0, 10),
  isCompleteReferenceSession(candles, indices) {
    return indices.length === 28 && indices.every((index, i) => i === 0 || candles[index].openTime - candles[indices[i - 1]].openTime === 900);
  },
  rules,
};
function rows(days = 12) {
  const candles = [];
  for (let day = 0; day < days; day++) for (let bar = 0; bar < 96; bar++) {
    const signal = bar === 32, horizon = bar >= 33 && bar < 53;
    candles.push({ openTime: first + day * 86400 + bar * 900, open: 100,
      high: signal ? 103 : horizon ? 102 : 101, low: horizon ? 98 : 99,
      close: signal ? 102 : 100, tickVolume: 10 });
  }
  return { candles };
}
const now = '2026-12-01T00:00:00.000Z';
function digest(value) { return crypto.createHash('sha256').update(value).digest('hex'); }
function fakeModels(root) {
  const fingerprints = {};
  for (const file of MODEL_FILES) {
    const full = path.join(root, file); fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, file); fingerprints[file] = digest(fs.readFileSync(full));
  }
  return fingerprints;
}

test('freezes all candidates newest-first with bounded deterministic batches', () => {
  const plan = createPlan(rows(), helpers, {}, now);
  assert.deepEqual(plan.payload.dataset, DATASET); assert.equal(plan.payload.completeReferenceDays, 12);
  assert.equal(plan.payload.candidates.length, 12); assert.equal(plan.payload.candles.length, 1152);
  assert.equal(planBatch(plan, 0).candidateBars.length, 5); assert.equal(planBatch(plan, 2).candidateBars.length, 2);
  assert.equal(planBatch(plan, 0).totalBatches, 3);
  assert.ok(planBatch(plan, 0).candidateBars[0] > planBatch(plan, 1).candidateBars[0]);
  assert.throws(() => planBatch(plan, 3), /outside/);
});

test('preserves candidates with missing horizon bars instead of selecting them for collection', () => {
  const data = rows(3); data.candles = data.candles.filter(c => c.openTime !== first + 86400 + 39 * 900);
  const plan = createPlan(data, helpers, {}, now);
  assert.equal(plan.payload.candidates.length, 3);
  const blocked = plan.payload.candidates.find(c => c.entryBarOpenSeconds === first + 86400 + 33 * 900);
  assert.equal(blocked.captureEligibility, 'missing-or-noncontiguous-horizon-bars');
  assert.equal(planBatch(plan, 0).candidateBars.length, 2);
  assert.ok(!planBatch(plan, 0).candidateBars.includes(blocked.entryBarOpenSeconds));
});

test('detects plan corruption, invalid dataset and incorrect eligibility', () => {
  let plan = createPlan(rows(2), helpers, {}, now); plan.payload.candles[0].open = 102;
  assert.throws(() => validatePlan(plan), /checksum/);
  plan = createPlan(rows(2), helpers, {}, now); plan.payload.dataset = { ...plan.payload.dataset, server: 'other' };
  plan.sha256 = digest(JSON.stringify(plan.payload));
  assert.throws(() => validatePlan(plan), /dataset/);
  plan = createPlan(rows(2), helpers, {}, now); plan.payload.candidates[0].captureEligibility = 'missing-or-noncontiguous-horizon-bars';
  plan.sha256 = digest(JSON.stringify(plan.payload));
  assert.throws(() => validatePlan(plan), /eligibility/);
});

test('rejects changed model files, changed rules and a forged candidate list', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gold5-plan-model-'));
  try {
    const fingerprints = fakeModels(root), plan = createPlan(rows(2), helpers, fingerprints, now);
    verifyModel(plan, root, helpers);
    assert.throws(() => verifyModel(plan, root, { ...helpers, rules: { ...rules, stopAtrFloor: 0.5 } }), /rule geometry/);
    const forged = JSON.parse(JSON.stringify(plan)); forged.payload.candidates.pop(); forged.sha256 = digest(JSON.stringify(forged.payload));
    assert.throws(() => verifyModel(forged, root, helpers), /candidate list/);
    fs.appendFileSync(path.join(root, MODEL_FILES[0]), 'changed');
    assert.throws(() => verifyModel(plan, root, helpers), /model files changed/);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('CLI creates a private exclusive plan from a read-only query and batches it offline', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gold5-plan-cli-'));
  try {
    fakeModels(root);
    for (const file of MODEL_FILES.filter(name => !name.startsWith('dist/'))) {
      fs.copyFileSync(path.join(__dirname, '..', file), path.join(root, file));
    }
    const analysis = path.join(root, 'dist', 'analysis');
    fs.writeFileSync(path.join(analysis, 'indicators.js'), `exports.buildFeatures = ${helpers.buildFeatures.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'backtest.js'), `exports.brokerHour = ${helpers.brokerHour.toString()};\n`);
    fs.writeFileSync(path.join(analysis, 'session-breakout.js'), `
      exports.brokerDateKey = ${helpers.brokerDateKey.toString()};
      exports.isCompleteReferenceSession = ${helpers.isCompleteReferenceSession.toString().replace(/^isCompleteReferenceSession/, 'function')};
      exports.GOLD_SESSION_BREAKOUT_RULES = ${JSON.stringify(rules)};\n`);
    const db = path.join(root, 'db.json'); fs.writeFileSync(db, JSON.stringify(rows(2)));
    const preload = path.join(root, 'mock.cjs');
    fs.writeFileSync(preload, `const fs=require('node:fs'); const cp=require('node:child_process');
      cp.execFileSync=(cmd,args,o)=>{if(cmd!=='docker'||!o.input.includes('BEGIN READ ONLY')||!o.input.includes('XMGlobal-MT5 5')||/\\b(?:INSERT|UPDATE|DELETE|DROP)\\b/i.test(o.input)) throw Error('unsafe query');return fs.readFileSync(${JSON.stringify(db)},'utf8');};`);
    const cli = path.join(root, 'scripts', 'gold5-research-plan.cjs'), file = path.join(root, 'plan.json');
    const env = { ...process.env, TA_REPO: root };
    const created = JSON.parse(execFileSync(process.execPath, ['-r', preload, cli, 'create', file], { env, encoding: 'utf8' }));
    assert.equal(created.candidates, 2); assert.equal(created.status, 'created');
    assert.equal(fs.statSync(file).mode & 0o077, 0);
    const original = fs.readFileSync(file, 'utf8');
    const repeated = spawnSync(process.execPath, ['-r', preload, cli, 'create', file], { env, encoding: 'utf8' });
    assert.notEqual(repeated.status, 0); assert.equal(fs.readFileSync(file, 'utf8'), original);
    const noDb = path.join(root, 'no-db.cjs');
    fs.writeFileSync(noDb, `require('node:child_process').execFileSync=()=>{throw Error('unexpected database access')}`);
    const batch = JSON.parse(execFileSync(process.execPath, ['-r', noDb, cli, 'batch', file, '0'], { env, encoding: 'utf8' }));
    assert.equal(batch.candidateBars.length, 2); assert.equal(batch.totalBatches, 1);
    const wineRoot = path.join(root, 'wine'); fs.mkdirSync(wineRoot);
    let replay = JSON.parse(execFileSync(process.execPath, ['-r', noDb, cli, 'replay', file, wineRoot, '0'], { env, encoding: 'utf8' }));
    assert.equal(replay.candidates.length, 2); assert.ok(replay.candidates.every(row => row.status === 'missing-capture-pair'));
    assert.equal(replay.registeredStrategy, false);
    const files = path.join(wineRoot, 'MQL5', 'Files'); fs.mkdirSync(files, { recursive: true });
    const entry = batch.candidateBars[0], startMs = entry * 1000;
    const chunks = Array.from({ length: 20 }, (_, i) => {
      const fromMs = startMs + i * 900000;
      const ticks = [{ timeMs: fromMs + 88, bid: 100, ask: 100.2, flags: 6 },
        { timeMs: fromMs + 1137, bid: 100.1, ask: 100.3, flags: 2 }];
      if (i === 0) ticks.push({ timeMs: fromMs + 4000, bid: 101.6, ask: 101.8, flags: 6 });
      return { fromMs, throughMs: fromMs + 899999, copyError: 0, tickCount: ticks.length, ticks };
    });
    const capture = { format: 'mt5-raw-quote-horizon-v1',
      request: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', recordsKind: 'raw-quote-updates', copyMode: 'COPY_TICKS_INFO', error: 0, fromMs: startMs, throughMs: startMs + 20 * 900000 - 1 },
      metadata: { barOpenMs: startMs, barOpenPrice: 100, chartPriceBasis: 'bid', barCount: 20, barOpenLabelsMs: chunks.map(c => c.fromMs) },
      chunks, summary: { tickCount: 41, sameTimestampPairs: 0, replayIneligibleQuotes: 0 } };
    for (const suffix of ['a', 'b']) fs.writeFileSync(path.join(files, `gold-quote-horizon-${entry}-${suffix}.json`), JSON.stringify(capture));
    replay = JSON.parse(execFileSync(process.execPath, ['-r', noDb, cli, 'replay', file, wineRoot, '0'], { env, encoding: 'utf8' }));
    assert.equal(replay.candidates[0].status, 'replayed'); assert.equal(replay.candidates[0].outcome, 'target-trigger-observed');
    assert.equal(replay.candidates[1].status, 'missing-capture-pair');
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});
