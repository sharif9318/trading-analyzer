'use strict';

// Read-only exploratory replay of explicitly selected GOLD candidates.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { inspectQuoteHorizon } = require('../src/analysis/inspect-research-quote-horizon.cjs');
const { inspectQuoteWindow } = require('../src/analysis/inspect-research-quote-window.cjs');
const { SQL, replayCandidateHorizon } = require('./gold5-candidate-horizon-replay.cjs');

const MAX_DIRECTORIES = 30000;
const MAX_TARGETS = 5;

function parseTargets(values) {
  if (!Array.isArray(values) || values.length < 1 || values.length > MAX_TARGETS) {
    throw new Error(`Provide 1 to ${MAX_TARGETS} candidate bar labels`);
  }
  const parsed = values.map(value => {
    if (typeof value !== 'string' || !/^[0-9]+$/.test(value)) throw new Error('Candidate labels must be integer seconds');
    const n = Number(value);
    if (!Number.isSafeInteger(n) || n < 946684800 || n > 4102444800 || n % 900 !== 0) {
      throw new Error('Candidate labels must be safe, plausible, M15-aligned seconds');
    }
    return n;
  });
  if (new Set(parsed).size !== parsed.length) throw new Error('Candidate labels must be distinct');
  return parsed;
}

function scanCaptures(root, targets) {
  if (!root || !path.isAbsolute(root) || !fs.statSync(root).isDirectory()) throw new Error('Capture root must be an absolute directory');
  const groups = new Map(targets.map(n => [n, { horizons: [], windows: [], partialFiles: 0 }]));
  const pending = [root];
  let seen = 0;
  while (pending.length) {
    if (++seen > MAX_DIRECTORIES) throw new Error('Capture directory scan exceeded its bound');
    const directory = pending.pop();
    const isFiles = path.basename(directory) === 'Files' && path.basename(path.dirname(directory)) === 'MQL5';
    for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
      // Do not follow directory symlinks or accept symlinked captures.
      if (entry.isDirectory()) { pending.push(path.join(directory, entry.name)); continue; }
      if (!isFiles || !entry.isFile()) continue;
      const match = /^gold-quote-(horizon|window)-(\d+)-[^/]+\.(json|partial)$/.exec(entry.name);
      if (!match) continue;
      const group = groups.get(Number(match[2]));
      if (!group) continue;
      if (match[3] === 'partial') { group.partialFiles++; continue; }
      const fullPath = path.join(directory, entry.name);
      const info = { path: fullPath, name: entry.name, modifiedMs: fs.statSync(fullPath).mtimeMs };
      (match[1] === 'horizon' ? group.horizons : group.windows).push(info);
    }
  }
  for (const group of groups.values()) {
    for (const list of [group.horizons, group.windows]) {
      // Capture names and mtimes choose files; actual contents are independently validated.
      list.sort((a, b) => b.modifiedMs - a.modifiedMs || b.name.localeCompare(a.name));
    }
  }
  return groups;
}

function readCapture(file, max) {
  const stat = fs.statSync(file);
  if (!stat.isFile() || stat.size > max || !file.endsWith('.json')) throw new Error('Capture is not a finalized file or exceeds its size limit');
  return JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
}

function shortWindowFromHorizon(horizon) {
  const inspection = inspectQuoteHorizon(horizon);
  if (!inspection.passesEntryAlignmentChecks) throw new Error('Second horizon is not eligible for entry alignment');
  const fromMs = horizon.request.fromMs;
  const throughMs = fromMs + 29999;
  const ticks = horizon.chunks[0].ticks.filter(t => t.timeMs <= throughMs);
  const window = {
    format: 'mt5-raw-quote-window-v1',
    request: { ...horizon.request, throughMs },
    metadata: { barOpenMs: fromMs, barOpenPrice: horizon.metadata.barOpenPrice,
      chartPriceBasis: horizon.metadata.chartPriceBasis, tickCount: ticks.length,
      sameTimestampPairs: 0, replayIneligibleQuotes: 0 },
    ticks,
  };
  inspectQuoteWindow(window);
  return window;
}

function differentFiles(a, b) {
  const x = fs.statSync(a, { bigint: true }), y = fs.statSync(b, { bigint: true });
  return !(x.dev === y.dev && x.ino === y.ino);
}

function chooseFiles(group) {
  if (group.horizons.length === 0) return null;
  const primary = group.horizons[0];
  if (group.windows.length > 0) return { primary, comparison: group.windows[0], comparisonType: 'earlier-window-file' };
  if (group.horizons.length > 1) return { primary, comparison: group.horizons[1], comparisonType: 'second-horizon-file' };
  return null;
}

function replayBatch(groups, targets, data, helpers) {
  return targets.map(entryBarOpenSeconds => {
    const group = groups.get(entryBarOpenSeconds), chosen = chooseFiles(group);
    const base = { entryBarOpenSeconds, horizonFilesFound: group.horizons.length,
      shortWindowFilesFound: group.windows.length, partialFilesFound: group.partialFiles };
    if (!chosen) return { ...base, status: 'missing-capture-pair' };
    const files = [chosen.primary.name, chosen.comparison.name];
    try {
      if (!differentFiles(chosen.primary.path, chosen.comparison.path)) throw new Error('The two names refer to the same file');
      const horizon = readCapture(chosen.primary.path, 32 * 1024 * 1024);
      const compared = readCapture(chosen.comparison.path, chosen.comparisonType === 'earlier-window-file' ? 8 * 1024 * 1024 : 32 * 1024 * 1024);
      if (horizon.request?.fromMs !== entryBarOpenSeconds * 1000) throw new Error('Horizon contents do not match the selected bar');
      const window = chosen.comparisonType === 'earlier-window-file' ? compared : shortWindowFromHorizon(compared);
      const replay = replayCandidateHorizon(data, horizon, window, helpers);
      return { ...base, status: 'replayed', files, comparisonType: chosen.comparisonType,
        direction: replay.direction, outcome: replay.outcome,
        hypotheticalEntry: replay.hypotheticalEntry, triggerQuote: replay.triggerQuote };
    } catch (error) {
      return { ...base, status: 'replay-rejected', files, reason: error.message };
    }
  });
}

function main() {
  const root = process.argv[2];
  const targets = parseTargets(process.argv.slice(3));
  const groups = scanCaptures(root, targets);
  let rows;
  if (targets.some(target => chooseFiles(groups.get(target)))) {
    const repo = process.env.TA_REPO || path.join(os.homedir(), 'Desktop', 'trading-analyzer-recovered');
    const { buildFeatures } = require(path.join(repo, 'dist', 'analysis', 'indicators.js'));
    const { brokerHour } = require(path.join(repo, 'dist', 'analysis', 'backtest.js'));
    const { brokerDateKey, isCompleteReferenceSession, GOLD_SESSION_BREAKOUT_RULES } =
      require(path.join(repo, 'dist', 'analysis', 'session-breakout.js'));
    const raw = execFileSync('docker', ['exec', '-i', 'trading-analyzer-postgres-1', 'sh', '-c',
      'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
      { input: SQL, encoding: 'utf8', timeout: 30000, maxBuffer: 16 * 1024 * 1024 });
    rows = replayBatch(groups, targets, JSON.parse(raw.trim()), {
      buildFeatures, brokerHour, brokerDateKey, isCompleteReferenceSession, rules: GOLD_SESSION_BREAKOUT_RULES,
    });
  } else {
    rows = targets.map(entryBarOpenSeconds => {
      const group = groups.get(entryBarOpenSeconds);
      return { entryBarOpenSeconds, horizonFilesFound: group.horizons.length, shortWindowFilesFound: group.windows.length,
        partialFilesFound: group.partialFiles, status: 'missing-capture-pair' };
    });
  }
  const output = {
    purpose: 'exploratory-selected-candidates-provider-quote-replay',
    dataset: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', timeframe: 'PERIOD_M15' },
    registeredStrategy: false, selectedCandidates: targets.length, candidates: rows,
    assumptions: { signalTime: 'first provider-returned entry-bar quote', entryLatencyMs: 1000,
      stopTargetTrigger: 'first crossing quote with zero additional exit delay', timeoutExit: 'not-modeled' },
    limitation: 'Exploratory selected candidates only; not a profitability result. Different files do not prove independent provider requests or complete history. Real execution, slippage, commissions, financing and timeout exits are not modeled. Timestamps are raw broker labels.',
  };
  process.stdout.write(`${JSON.stringify(output, null, 2)}\n`);
}

if (require.main === module) {
  try { main(); }
  catch (error) { process.stderr.write(`Batch replay failed: ${error.message}\n`); process.exitCode = 1; }
}

module.exports = { parseTargets, scanCaptures, shortWindowFromHorizon, replayBatch };
