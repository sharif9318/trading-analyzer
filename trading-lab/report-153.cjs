'use strict';
// Offline only. Read the same frozen case identities and rules as the dashboard.
const { readFileSync, readdirSync, statSync } = require('node:fs');
const { homedir } = require('node:os');
const { join } = require('node:path');
const { createHash } = require('node:crypto');
require('./coverage.js');
require('./engine.js');

function snapshot() {
  const html = readFileSync(join(__dirname, 'TradingAnalyzer.html'), 'utf8');
  const payload = html.match(/id="payload">([^<]*)<\/script>/)?.[1];
  // Pin the December snapshot, including both case lists and their target assignments.
  if (!payload || createHash('sha256').update(payload).digest('hex') !==
      'e91c057b836be0055f21aff348badf563ef52858293ef4a889308a6490c29f7f') {
    throw Error('Expected the frozen December 2026 dashboard data.');
  }
  return JSON.parse(payload);
}

function skippedRows(texts, missed) {
  if (!texts.length) return { rows: [], failed: 0, missing: missed.map((_, i) => i + 1) };
  // Validate all batches together before extracting any marks. An identical retry
  // may repeat a checked row. A later failure never replaces a checked result.
  const { failed, missing } = QuoteCoverage.read(texts, missed);
  const keys = QuoteCoverage.header.split(',');
  const rows = new Map();
  for (const text of texts) {
    for (const line of text.trimEnd().split(/\r?\n/).slice(1)) {
      const fields = line.split(',');
      const get = name => fields[keys.indexOf(name)];
      if (get('status') !== 'checked') continue;
      const id = Number(get('case_id'));
      const { time, move } = missed[id - 1];
      rows.set(id, {
        time, move, original: get('baseline_result'), peak: Number(get('before_stop_mfe_R')),
        endR: Number(get('stop_or_final_R')), stopTime: Number(get('stop_ms'))
      });
    }
  }
  return { rows: [...rows.values()], failed, missing };
}

function summarize(texts = []) {
  const { cases, missed, otherClear, otherAmbiguous } = snapshot();
  const { rows, failed, missing } = skippedRows(texts, missed);
  const count = outcome => rows.filter(row => row.original === outcome).length;
  const forestHits = cases.filter(row => row.original === 'target').length;
  const knownHits = forestHits + count('target');
  const unknown = missing.length;
  const extra = 0.05;
  function results(entries, key) {
    const fixed = Replay.replay(entries, key, '1.50', 'quote', extra);
    const scaled = Replay.replay(entries, key, 'move', 'quote', extra);
    return {
      taken: fixed.n, hits: fixed.correct, precision: fixed.precision,
      fixedNetR: fixed.total, fixedMaxDrawdownR: fixed.maxDD,
      scaledNetR: scaled.total, scaledMaxDrawdownR: scaled.maxDD
    };
  }
  function allEntries() {
    // Use the replay engine's always-selected flag only for this hypothetical.
    const all = [...cases, ...rows].sort((a, b) => a.time - b.time);
    return results(all.map(row => ({ ...row, take: true })), 'take');
  }
  const rules = {};
  for (const [key, name] of Replay.rules) {
    const metrics = results(cases, key);
    rules[name] = {
      ...metrics, recallWithinForest: metrics.hits / forestHits,
      recallAllQuoteBounds: [metrics.hits / (knownHits + unknown), metrics.hits / knownHits],
      recallAllCandleBounds: [
        metrics.hits / (forestHits + otherClear + otherAmbiguous),
        metrics.hits / (forestHits + otherClear)
      ]
    };
  }
  return {
    study: 'XMGlobal-MT5 5 EURUSD EMA, January–November 2026, 1.5R label',
    scenario: 'Bid/ask summaries, trigger-quote stops, timeout marks, 0.05R extra per entry. Hypothetical.',
    quotes: {
      checked: cases.length + rows.length, unknown, totalHitBounds: [knownHits, knownHits + unknown],
      skipped: { checked: rows.length, targets: count('target'), stops: count('stop'),
        timeouts: count('timeout'), casesWithFailedAttempt: failed, unresolvedIds: missing }
    },
    skippedCandleProxy: { targets: otherClear, ambiguous: otherAmbiguous },
    rules,
    // Replay every candidate only with complete coverage. No performance estimate
    // from the subset for which the provider happened to return data.
    takeAll153: unknown ? null : allEntries()
  };
}

if (require.main === module) {
  try {
    let paths = process.argv.slice(2);
    if (paths.length === 1 && paths[0] === '--mt5') {
      const dir = join(homedir(), 'Library/Application Support/net.metaquotes.wine.metatrader5',
        'drive_c/Program Files/MetaTrader 5/MQL5/Files');
      paths = readdirSync(dir).filter(name => /^EURUSDSkipped107_.*\.csv$/i.test(name))
        .sort().map(name => join(dir, name));
    }
    if (paths.length > 120) throw Error('Choose up to 120 exports.');
    const texts = paths.map(path => {
      const file = statSync(path);
      if (!file.isFile() || file.size > 256 * 1024) throw Error('Expected a small Skipped107 CSV.');
      return readFileSync(path, 'utf8');
    });
    console.log(JSON.stringify(summarize(texts), null, 2));
  } catch (err) {
    console.error(err.code ? 'Unable to read the dashboard or an export.' : err.message);
    process.exitCode = 1;
  }
}
module.exports = { snapshot, summarize };
