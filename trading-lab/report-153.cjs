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
      const { time, move, sign, payoff } = missed[id - 1];
      rows.set(id, {
        time, move, side: sign > 0 ? 'BUY' : 'SELL', payoff, rf2: false,
        risk: Number(get('risk_pips')),
        original: get('baseline_result'), peak: Number(get('before_stop_mfe_R')),
        endR: Number(get('stop_or_final_R')), stopTime: Number(get('stop_ms'))
      });
    }
  }
  return { rows: [...rows.values()], failed, missing };
}

// These two archived CSVs have no quoted fields. Check the exact files before
// parsing so a later refit cannot silently change the comparison.
function frozenTable(name, digest) {
  const data = readFileSync(join(__dirname, 'EURUSD_recall', 'results', name));
  if (createHash('sha256').update(data).digest('hex') !== digest) {
    throw Error('Expected the frozen 2026 study file ' + name);
  }
  const [header, ...lines] = data.toString('utf8').trimEnd().split(/\r?\n/);
  const keys = header.split(',');
  return lines.map(line => {
    const fields = line.split(',');
    return Object.fromEntries(keys.map((k, i) => [k, fields[i]]));
  });
}

function compareFullPool(cases, rows, results) {
  const signals = frozenTable('all_2026.csv',
    'd5f0a376940805b8c31b6f842cb8cb9722c99f3de5484fcb70c97cb70ee15ce7');
  const cuts = frozenTable('calibration.csv',
    'ddd4300b0087c93081d0c229ffe229d7a7b902df89d37749f9edde8869b420f7')
    .filter(c => c.evaluation_year === '2026' && c.universe === 'ema' && c.chosen_for_model === 'True');
  const all = [...cases, ...rows].sort((a, b) => a.time - b.time);
  const transitions = {};
  for (const [i, row] of all.entries()) {
    const s = signals[i];
    if (row.time !== Number(s.entry) || row.rf2 !== (s.RF2 === 'True') ||
        row.side !== (s.direction === 'long' ? 'BUY' : 'SELL') ||
        row.move !== Number(s.move_scaled_tp_R) || row.payoff !== Number(s.expected_payoff_tp_R)) {
      throw Error('Quote identity or target differs from the archived 2026 study.');
    }
    if (!row.rf2) {
      const key = s.original_result + ' -> ' + row.original;
      transitions[key] = (transitions[key] || 0) + 1;
    }
  }
  const hits = all.filter(row => row.original === 'target').length;
  function evaluate(select) {
    const entries = all.map((row, i) => ({ ...row, take: select(row, signals[i]) }));
    const metrics = results(entries, 'take');
    const recovered = entries.filter(row => row.take && !row.rf2);
    return { ...metrics, recallAll: metrics.hits / hits, fromSkipped: recovered.length,
      hitsFromSkipped: recovered.filter(row => row.original === 'target').length };
  }
  const alternatives = {};
  for (const cut of cuts) {
    const chosen = cut.chosen_policy === 'True';
    const metrics = evaluate((_, s) => {
      const take = Number(s[cut.model + '_score']) >= Number(cut.threshold);
      if (take !== (s['ema_' + cut.model] === 'True') || (chosen && take !== (s.ema_policy === 'True'))) {
        throw Error('Selection differs from the archived calibration.');
      }
      return take;
    });
    alternatives[cut.model] = { chosenInCalibration: chosen, ...metrics };
  }
  return { all: evaluate(() => true), skippedOnly: evaluate(row => !row.rf2),
    skippedCandleToQuote: transitions, alternatives };
}

// A constant extra round-trip charge in pips replaces the 0.05R scenario.
// Each checked row's risk is its own quote-based initial stop distance in pips.
function pipSensitivity(replay) {
  const kept = replay.rows.filter(r => r.kept);
  if (!kept.length || kept.some(r => !Number.isFinite(r.risk) || r.risk <= 0)) {
    throw Error('Expected positive quote risk in pips for each selection.');
  }
  const grossR = kept.reduce((sum, r) => sum + r.gross, 0);
  const perPip = kept.reduce((sum, r) => sum + 1 / r.risk, 0);
  return {
    beforeExtraR: grossR,
    breakEvenExtraPips: grossR >= 0 ? grossR / perPip : null,
    scenarios: [0.25, 0.5, 1].map(extraPips => {
      let total = 0, peak = 0, maxDrawdownR = 0;
      for (const row of kept) {
        total += row.gross - extraPips / row.risk;
        peak = Math.max(peak, total);
        maxDrawdownR = Math.max(maxDrawdownR, peak - total);
      }
      return { extraPips, netR: total, maxDrawdownR };
    })
  };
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
      scaledNetR: scaled.total, scaledMaxDrawdownR: scaled.maxDD,
      pipSensitivity: { fixed: pipSensitivity(fixed), scaled: pipSensitivity(scaled) }
    };
  }
  // Never estimate full-pool performance from just the available cases.
  const full = unknown ? null : compareFullPool(cases, rows, results);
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
    pipScenario: 'Extra round-trip pips replace the 0.05R charge. Null break-even means a loss before extra cost.',
    quotes: {
      checked: cases.length + rows.length, unknown, totalHitBounds: [knownHits, knownHits + unknown],
      skipped: { checked: rows.length, targets: count('target'), stops: count('stop'),
        timeouts: count('timeout'), casesWithFailedAttempt: failed, unresolvedIds: missing }
    },
    skippedCandleProxy: { targets: otherClear, ambiguous: otherAmbiguous },
    rules,
    takeAll153: full?.all ?? null,
    skippedOnly: full?.skippedOnly ?? null,
    skippedCandleToQuote: full?.skippedCandleToQuote ?? null,
    fullPoolAlternatives: full?.alternatives ?? null
  };
}

function readExports(paths) {
  if (paths.length === 1 && paths[0] === '--mt5') {
    const dir = join(homedir(), 'Library/Application Support/net.metaquotes.wine.metatrader5',
      'drive_c/Program Files/MetaTrader 5/MQL5/Files');
    paths = readdirSync(dir).filter(name => /^EURUSDSkipped107_.*\.csv$/i.test(name))
      .sort().map(name => join(dir, name));
  }
  if (paths.length > 120) throw Error('Choose up to 120 exports.');
  return paths.map(path => {
    const file = statSync(path);
    if (!file.isFile() || file.size > 256 * 1024) throw Error('Expected a small Skipped107 CSV.');
    return readFileSync(path, 'utf8');
  });
}

if (require.main === module) {
  try {
    console.log(JSON.stringify(summarize(readExports(process.argv.slice(2))), null, 2));
  } catch (err) {
    console.error(err.code ? 'Unable to read the dashboard or an export.' : err.message);
    process.exitCode = 1;
  }
}
module.exports = { snapshot, summarize, skippedRows, readExports, pipSensitivity };
