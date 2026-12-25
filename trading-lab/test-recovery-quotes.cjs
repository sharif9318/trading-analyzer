'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { snapshot } = require('./report-153.cjs');
const { recoveryQuotes } = require('./recovery-quotes.cjs');

const { missed } = snapshot();
const csv = rows => [QuoteCoverage.header, ...rows.map(r => r.join(','))].join('\r\n');

// Synthetic paths follow the pinned setup geometry. A target may precede a later stop.
function sample(r, i, peak = .4, mark = -.2) {
  const bid = r.open, ask = bid + .00001, t = r.time * 1000 + 20;
  const risk = Math.max(.75 * r.atr, r.sign * ((r.sign > 0 ? ask : bid) - r.boundary));
  const stop = mark <= -1 ? t + 1000 : 0;
  const result = tp => peak >= tp ? 'target' : stop ? 'stop' : 'timeout';
  return [i + 1, r.time, r.sign, 'checked', 20, 0, 100, bid, ask, t, (risk * 1e4).toFixed(10),
    0, 0, peak, stop, mark, result(1.5), peak >= 1.5 ? t + 500 : stop, r.move, result(r.move),
    r.payoff, result(r.payoff), result(2.25), peak >= r.move ? r.move : stop ? -1 : mark];
}

test('recovery rejects absent, partial, failed and conflicting batches before emitting data', () => {
  const command = spawnSync(process.execPath, [require.resolve('./recovery-quotes.cjs')], { encoding: 'utf8' });
  assert.equal(command.status, 1);
  assert.equal(command.stdout, '');
  assert.match(command.stderr, /107 checked/);
  const rows = missed.map((r, i) => sample(r, i));
  assert.throws(() => recoveryQuotes([csv(rows.slice(1))]), /Unresolved: 1/);
  const failed = rows[0].with(3, 'history_unavailable').with(5, 4403);
  assert.throws(() => recoveryQuotes([csv([failed, ...rows.slice(1)])]), /Unresolved: 1/);
  const conflict = sample(missed[0], 0, 3);
  assert.throws(() => recoveryQuotes([csv(rows), csv([conflict])]), /Conflicting/);
});

test('recovery emits a minimal ordered ledger, preserving the original decisions and retry semantics', () => {
  const rows = missed.map((r, i) => sample(r, i));
  const ledger = recoveryQuotes([csv(rows.slice(40).reverse()), csv(rows.slice(0, 41).reverse())]);
  assert.equal(ledger.length, 153);
  assert.equal(ledger.filter(r => r.rf2).length, 46);
  assert.equal(ledger.filter(r => r.agreement).length, 11);
  assert.equal(ledger.filter(r => r.expanded).length, 29);
  assert.equal(ledger.filter(r => r.rf2 && r.original === 'target').length, 14);
  assert.ok(ledger.every((r, i) => Number.isSafeInteger(r.time) && (!i || r.time > ledger[i - 1].time)));
  assert.ok(ledger.every(r => ['BUY', 'SELL'].includes(r.side)));
  assert.ok(ledger.filter(r => !r.rf2).every(r => r.agreement === false && r.expanded === false));
  for (const row of ledger) {
    assert.deepEqual(Object.keys(row).sort(), ['agreement', 'expanded', 'fixedR', 'move', 'original',
      'payoff', 'rf2', 'scaledR', 'side', 'time']);
  }
});

test('recovery uses nominal targets, trigger stops and timeout marks before extra costs', () => {
  const rows = missed.map((r, i) => sample(r, i));
  const lower = missed.findIndex(r => r.move < 1.5);
  const higher = missed.findIndex(r => r.move > 1.5);
  const stop = missed.findIndex((_, i) => i !== lower && i !== higher);
  rows[lower] = sample(missed[lower], lower, missed[lower].move, -.2);
  rows[higher] = sample(missed[higher], higher, 1.5, -1.25);
  rows[stop] = sample(missed[stop], stop, .4, -1.25);
  const skipped = recoveryQuotes([csv(rows)]).filter(r => !r.rf2);
  const marks = i => [skipped[i].original, skipped[i].fixedR, skipped[i].scaledR];
  assert.deepEqual(marks(lower), ['timeout', -.2, missed[lower].move]);
  assert.deepEqual(marks(higher), ['target', 1.5, -1.25]);
  assert.deepEqual(marks(stop), ['stop', -1.25, -1.25]);
});

test('optional risk for pip stress is the checked stop distance of each entry', () => {
  const rows = missed.map((r, i) => sample(r, i));
  const all = recoveryQuotes([csv(rows)], true);
  assert.ok(all.every(row => Number.isFinite(row.risk_pips) && row.risk_pips > 0));
  assert.deepEqual(all.filter(row => !row.rf2).map(row => row.risk_pips), rows.map(r => Number(r[10])));
  assert.deepEqual(all.filter(row => row.rf2).map(row => row.risk_pips), snapshot().cases.map(c => c.risk));
});
