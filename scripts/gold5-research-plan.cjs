'use strict';

// Immutable, local, exploratory server-5 GOLD candidate plan. No orders or DB writes.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { SQL } = require('./gold5-candidate-horizon-replay.cjs');
const { parseCandles, findCandidateEntries } = require('./gold5-research-readiness.cjs');
const { scanCaptures, replayBatch } = require('./gold5-multi-candidate-replay.cjs');

const DATASET = Object.freeze({ source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', timeframe: 'PERIOD_M15' });
const MODEL_FILES = Object.freeze([
  'dist/analysis/indicators.js', 'dist/analysis/backtest.js', 'dist/analysis/session-breakout.js',
  'scripts/gold5-research-readiness.cjs', 'scripts/gold5-candidate-entry-check.cjs',
  'scripts/gold5-candidate-horizon-replay.cjs', 'scripts/gold5-multi-candidate-replay.cjs',
  'scripts/gold5-research-plan.cjs',
  'src/analysis/research-tick-replay.cjs', 'src/analysis/inspect-research-quote-window.cjs',
  'src/analysis/inspect-research-quote-horizon.cjs',
]);
const BATCH_SIZE = 5;
const MAX_PLAN_BYTES = 16 * 1024 * 1024;

function sha256(data) { return crypto.createHash('sha256').update(data).digest('hex'); }
function modelFingerprints(repo) {
  const result = {};
  for (const name of MODEL_FILES) {
    const file = path.join(repo, name), stat = fs.statSync(file);
    if (!stat.isFile() || stat.size > MAX_PLAN_BYTES) throw new Error(`Invalid model file: ${name}`);
    result[name] = sha256(fs.readFileSync(file));
  }
  return result;
}
function loadHelpers(repo) {
  const { buildFeatures } = require(path.join(repo, 'dist', 'analysis', 'indicators.js'));
  const { brokerHour } = require(path.join(repo, 'dist', 'analysis', 'backtest.js'));
  const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
    require(path.join(repo, 'dist', 'analysis', 'session-breakout.js'));
  return { buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES };
}

function createPlan(data, helpers, fingerprints, createdAt) {
  const candles = parseCandles(data.candles);
  const found = findCandidateEntries(candles, helpers);
  if (helpers.rules.maxHoldingBars !== 20) throw new Error('Expected a 20-bar rule horizon');
  const times = new Set(candles.map(c => c.openTime));
  // Candle-label availability is a capture precondition, not an exit result.
  const candidates = found.candidates.map(row => {
    let count = 0;
    while (count < 20 && times.has(row.entryBarOpenSeconds + count * 900)) count++;
    return { signalBarOpenSeconds: row.signalBarOpenSeconds, entryBarOpenSeconds: row.entryBarOpenSeconds,
      captureEligibility: count === 20 ? 'eligible' : 'missing-or-noncontiguous-horizon-bars' };
  }).reverse();
  const payload = {
    format: 'gold5-frozen-research-plan-v1', dataset: DATASET, createdAtSystemUtc: createdAt,
    selection: 'latest-10000-candles-first-breakout-per-complete-day-newest-first',
    completeReferenceDays: found.completeReferenceDays, batchSize: BATCH_SIZE,
    ruleGeometry: helpers.rules, modelFingerprints: fingerprints, candles, candidates,
  };
  return { payload, sha256: sha256(JSON.stringify(payload)) };
}

function validatePlan(plan) {
  if (!plan || !plan.payload || typeof plan.sha256 !== 'string' ||
      !/^[0-9a-f]{64}$/.test(plan.sha256) || sha256(JSON.stringify(plan.payload)) !== plan.sha256) {
    throw new Error('Plan checksum does not match its contents');
  }
  const p = plan.payload;
  if (p.format !== 'gold5-frozen-research-plan-v1' || JSON.stringify(p.dataset) !== JSON.stringify(DATASET) ||
      p.batchSize !== BATCH_SIZE || !Array.isArray(p.candidates) || !p.modelFingerprints) {
    throw new Error('Plan format or dataset is invalid');
  }
  const candles = parseCandles(p.candles), times = new Set(candles.map(c => c.openTime));
  let previous = Infinity;
  for (const item of p.candidates) {
    const t = item?.entryBarOpenSeconds, s = item?.signalBarOpenSeconds;
    if (!Number.isSafeInteger(t) || !Number.isSafeInteger(s) || t % 900 !== 0 || s !== t - 900 ||
        t >= previous || !times.has(t) || !times.has(s)) throw new Error('Plan candidate timestamps are invalid');
    let count = 0;
    while (count < 20 && times.has(t + count * 900)) count++;
    if (item.captureEligibility !== (count === 20 ? 'eligible' : 'missing-or-noncontiguous-horizon-bars')) {
      throw new Error('Plan capture eligibility is inconsistent');
    }
    previous = t;
  }
  return p;
}
function planBatch(plan, index) {
  const p = validatePlan(plan);
  if (!Number.isSafeInteger(index) || index < 0) throw new Error('Batch index must be a nonnegative integer');
  const eligible = p.candidates.filter(row => row.captureEligibility === 'eligible');
  const batches = Math.ceil(eligible.length / BATCH_SIZE);
  if (index >= batches) throw new Error('Batch index is outside the plan');
  const rows = eligible.slice(index * BATCH_SIZE, (index + 1) * BATCH_SIZE);
  return { planSha256: plan.sha256, batchIndex: index, totalBatches: batches,
    candidateBars: rows.map(row => row.entryBarOpenSeconds),
    candidateBarsCsv: rows.map(row => row.entryBarOpenSeconds).join(',') };
}
function verifyModel(plan, repo, helpers) {
  const p = validatePlan(plan);
  const actual = modelFingerprints(repo);
  if (JSON.stringify(p.modelFingerprints) !== JSON.stringify(actual)) {
    throw new Error('Research model files changed since the plan was created; create a new plan');
  }
  if (JSON.stringify(p.ruleGeometry) !== JSON.stringify(helpers.rules)) {
    throw new Error('Research rule geometry changed since the plan was created');
  }
  const current = findCandidateEntries(parseCandles(p.candles), helpers);
  const expected = current.candidates.reverse();
  if (current.completeReferenceDays !== p.completeReferenceDays || expected.length !== p.candidates.length ||
      expected.some((row, i) => row.entryBarOpenSeconds !== p.candidates[i].entryBarOpenSeconds ||
        row.signalBarOpenSeconds !== p.candidates[i].signalBarOpenSeconds)) {
    throw new Error('Plan candidate list does not match its candles and rules');
  }
}
function readPlan(file) {
  if (!file || !path.isAbsolute(file) || !file.endsWith('.json')) throw new Error('Plan path must be an absolute .json file');
  const stat = fs.statSync(file);
  if (!stat.isFile() || stat.size > MAX_PLAN_BYTES) throw new Error('Plan is not a file or exceeds 16 MiB');
  const plan = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
  validatePlan(plan);
  return plan;
}
function loadDatabase() {
  const raw = execFileSync('docker', ['exec', '-i', 'trading-analyzer-postgres-1', 'sh', '-c',
    'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
    { input: SQL, encoding: 'utf8', timeout: 30000, maxBuffer: 16 * 1024 * 1024 });
  return JSON.parse(raw.trim());
}
function main() {
  const mode = process.argv[2], file = process.argv[3];
  const repo = process.env.TA_REPO || path.join(os.homedir(), 'Desktop', 'trading-analyzer-recovered');
  if (fs.realpathSync(repo) !== fs.realpathSync(path.join(__dirname, '..'))) {
    throw new Error('Executed script and model repository must be the same project');
  }
  if (mode === 'create') {
    if (!file || !path.isAbsolute(file) || !file.endsWith('.json')) throw new Error('Plan path must be an absolute .json path');
    if (fs.existsSync(file)) throw new Error('Plan file already exists; nothing was overwritten');
    const plan = createPlan(loadDatabase(), loadHelpers(repo), modelFingerprints(repo), new Date().toISOString());
    const content = `${JSON.stringify(plan)}\n`;
    if (Buffer.byteLength(content) > MAX_PLAN_BYTES) throw new Error('Plan would exceed 16 MiB');
    // Exclusive creation never overwrites an existing plan. If a write fails,
    // an incomplete file may remain and its checksum will fail validation.
    const fd = fs.openSync(file, 'wx', 0o600);
    try { fs.writeFileSync(fd, content); } finally { fs.closeSync(fd); }
    const eligible = plan.payload.candidates.filter(row => row.captureEligibility === 'eligible').length;
    process.stdout.write(`${JSON.stringify({ status: 'created', planFile: file, planSha256: plan.sha256,
      candles: plan.payload.candles.length, candidates: plan.payload.candidates.length,
      eligibleForContiguousCapture: eligible, missingOrNoncontiguous: plan.payload.candidates.length - eligible,
      batches: Math.ceil(eligible / BATCH_SIZE), limitation: 'Candidate timing only; no signal outcome or performance.' }, null, 2)}\n`);
    return;
  }
  const plan = readPlan(file);
  if (mode === 'batch') {
    if (!/^[0-9]+$/.test(process.argv[4] || '')) throw new Error('Provide a zero-based batch index');
    process.stdout.write(`${JSON.stringify(planBatch(plan, Number(process.argv[4])), null, 2)}\n`);
    return;
  }
  if (mode === 'replay') {
    const root = process.argv[4], indexText = process.argv[5];
    if (!/^[0-9]+$/.test(indexText || '')) throw new Error('Provide a zero-based batch index');
    const helpers = loadHelpers(repo);
    verifyModel(plan, repo, helpers);
    const batch = planBatch(plan, Number(indexText));
    const groups = scanCaptures(root, batch.candidateBars);
    const rows = replayBatch(groups, batch.candidateBars, { candles: plan.payload.candles }, helpers);
    process.stdout.write(`${JSON.stringify({ purpose: 'frozen-plan-selected-candidate-replay',
      dataset: DATASET, registeredStrategy: false, planSha256: plan.sha256,
      batchIndex: batch.batchIndex, totalBatches: batch.totalBatches, candidates: rows,
      limitation: 'One-second entry delay and zero additional stop/target delay are assumptions. Missing cases are visible; timeout exits, actual fills, slippage, commissions, financing and profitability are not modeled. Files do not prove complete or independent provider history. Times are raw broker labels.' }, null, 2)}\n`);
    return;
  }
  throw new Error('Usage: create PLAN.json | batch PLAN.json INDEX | replay PLAN.json MT5_ROOT INDEX');
}

if (require.main === module) {
  try { main(); }
  catch (error) { process.stderr.write(`Research plan failed: ${error.message}\n`); process.exitCode = 1; }
}
module.exports = { DATASET, MODEL_FILES, createPlan, validatePlan, planBatch, verifyModel };
