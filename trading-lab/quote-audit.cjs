'use strict';
// Read-only audit of the first historical quote and the fixed 1.5R barrier.
const { createHash } = require('node:crypto');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { snapshot, skippedRows, readExports } = require('./report-153.cjs');

function input(name, digest) {
  const data = readFileSync(join(__dirname, 'EURUSD_recall', 'inputs', name));
  if (createHash('sha256').update(data).digest('hex') !== digest) {
    throw Error('Expected the frozen research inputs.');
  }
  return data.toString('utf8');
}

// The pinned files and validated Skipped107 format contain no CSV quoting.
function* records(text, wanted = null) {
  const [header, ...lines] = text.trimEnd().split(/\r?\n/);
  const keys = header.replace(/^\ufeff/, '').split(',');
  for (const line of lines) {
    if (wanted && !wanted.has(line.slice(0, line.indexOf(',')))) continue;
    const fields = line.split(',');
    if (fields.length !== keys.length) throw Error('Invalid field count.');
    yield Object.fromEntries(keys.map((k, i) => [k, fields[i]]));
  }
}

// Format broker labels without any local time zone conversion.
const label = seconds => new Date(seconds * 1000).toISOString().slice(0, 16).replace('T', ' ');
const rounded = n => Number(n.toFixed(6));

function quantiles(values) {
  if (!values.length) return null;
  const sorted = values.slice().sort((a, b) => a - b);
  const percentile = p => {
    const x = (sorted.length - 1) * p, i = Math.floor(x);
    return rounded(sorted[i] + (sorted[Math.ceil(x)] - sorted[i]) * (x - i));
  };
  return { median: percentile(.5), p95: percentile(.95), max: percentile(1) };
}

function describe(rows) {
  const stops = rows.filter(r => r.result === 'stop');
  const delay = rows.map(r => r.delay);
  const exact = delay.filter(ms => ms === 0).length;
  function comparison(field) {
    const deltas = rows.map(r => rounded(r.spread - r[field]));
    return {
      wider: deltas.filter(d => d > 0).length, equal: deltas.filter(d => d === 0).length,
      narrower: deltas.filter(d => d < 0).length, quoteMinusProxyPips: quantiles(deltas)
    };
  }
  return {
    n: rows.length, atNominalMs: exact, afterNominalMs: rows.length - exact,
    atLeastOneSecond: delay.filter(ms => ms >= 1000).length, delayMs: quantiles(delay),
    spreadPips: quantiles(rows.map(r => r.spread)),
    vsSignalBar: comparison('signalSpread'), vsEntryBar: comparison('entrySpread'),
    riskChanged: rows.filter(r => r.riskDelta !== 0).length,
    absoluteRiskChangePips: quantiles(rows.map(r => Math.abs(r.riskDelta))),
    clearOutcomeDisagreements: rows.filter(r => r.candle !== 'ambiguous' && r.candle !== r.result).length,
    ambiguousCandles: rows.filter(r => r.candle === 'ambiguous').length,
    fixedStops: stops.length, stopOvershootR: quantiles(stops.map(r => r.overshoot)),
    totalStopOvershootR: rounded(stops.reduce((sum, r) => sum + r.overshoot, 0))
  };
}

function audit(texts) {
  const { cases, missed } = snapshot();
  const { rows, missing } = skippedRows(texts, missed);
  if (missing.length || rows.length !== 107 || cases.length !== 46) {
    throw Error('Need all 107 checked skipped summaries and the original 46.');
  }
  const original = input('targets46.csv', 'f61f600f0502a9f233028d3906d7d6e9254bd51e2ec89d6782ed879c967d2cf9');
  const quotes = new Map();
  // Only use checked rows after combined validation has excluded conflicts.
  for (const batch of [original, ...texts]) {
    for (const q of records(batch)) {
      if (q.status === 'checked') quotes.set(Number(q.entry_seconds), q);
    }
  }
  const signals = new Map();
  for (const s of records(input('signal_audit.csv', '8216eec01326d77ef3f475130fff3e52680bac63a3f0b339c3068c6dcc1c279e'))) {
    if (s.broker_time.startsWith('2026-')) signals.set(Number(s.entry), s);
  }
  const all = [...cases, ...rows];
  const wanted = new Set(all.flatMap(r => [label(r.time), label(r.time - 900)]));
  const bars = new Map();
  const m15 = input('EURUSD_M15_bars.csv', 'af082eff5186a6fec81c04c892f338a6a354f07377afb0b3f541ed5fd978b463');
  for (const bar of records(m15, wanted)) bars.set(bar.time, bar);
  if (signals.size !== 153 || quotes.size !== 153 || new Set(all.map(r => r.time)).size !== 153) {
    throw Error('Incomplete or duplicate cohort.');
  }
  const checked = all.map(r => {
    const q = quotes.get(r.time), s = signals.get(r.time);
    const before = bars.get(label(r.time - 900)), at = bars.get(label(r.time));
    const sign = r.side === 'BUY' ? 1 : -1;
    if (!q || !s || !at || !before || s.last_input_m15 !== before.time ||
        s.direction !== (sign > 0 ? 'long' : 'short') || Number(q.side) !== sign ||
        Number(q.move_target_R) !== r.move || Number(q.payoff_target_R) !== r.payoff ||
        Number(q.risk_pips) !== r.risk || Number(q.stop_or_final_R) !== r.endR ||
        q.baseline_result !== r.original || Number(q.bid) !== Number(at.open) ||
        ![before, at].every(b => b.server === 'XMGlobal-MT5 5' && Number(b.point) === .00001 &&
          Number(b.spread_points) > 0)) throw Error('Signal, quote or candle mismatch.');
    const delay = Number(q.entry_ms) - r.time * 1000;
    const points = (Number(q.ask) - Number(q.bid)) * 1e5;
    if (!Number.isSafeInteger(delay) || delay < 0 || delay >= 30000 ||
        !Number.isFinite(points) || points <= 0 || Math.abs(points - Math.round(points)) > 1e-7) {
      throw Error('Invalid first-quote time or price grid.');
    }
    return {
      delay, sign, spread: Math.round(points) / 10, signalSpread: Number(before.spread_points) / 10,
      entrySpread: Number(at.spread_points) / 10, riskDelta: rounded(r.risk - Number(s.initial_risk) * 1e4),
      result: r.original, candle: s.outcome, overshoot: Math.max(0, -1 - r.endR)
    };
  });
  return {
    scope: 'EURUSD EMA, January–November 2026. Historical first quotes within 30 seconds.',
    limits: 'Entry-bar spread is retrospective. No fill, commission, slippage or prior-year validation.',
    all: describe(checked), rf2: describe(checked.slice(0, cases.length)),
    skipped: describe(checked.slice(cases.length)),
    long: describe(checked.filter(r => r.sign === 1)), short: describe(checked.filter(r => r.sign === -1))
  };
}

if (require.main === module) {
  try {
    console.log(JSON.stringify(audit(readExports(process.argv.slice(2))), null, 2));
  } catch {
    console.error('Quote audit stopped. Verify the archived inputs and all 107 summaries with report-153.cjs.');
    process.exitCode = 1;
  }
}
module.exports = { audit };
