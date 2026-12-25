'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { snapshot } = require('./report-153.cjs');
const { audit } = require('./quote-audit.cjs');

const { missed } = snapshot();
const csv = rows => [QuoteCoverage.header, ...rows.map(r => r.join(','))].join('\r\n');
const change = (row, key, x) => row.with(QuoteCoverage.header.split(',').indexOf(key), x);

// One synthetic stop, one target followed by a later stop, then timeouts.
function sample(r, i, points = 30) {
  const bid = r.open, ask = bid + points * .00001;
  const time = r.time * 1000 + (i === 0 ? 0 : i === 1 ? 29999 : 100);
  const risk = Math.max(.75 * r.atr, r.sign * ((r.sign > 0 ? ask : bid) - r.boundary));
  const stop = i < 2 ? time + 2000 : 0;
  const peak = i === 1 ? 3 : .1;
  const result = i === 1 ? 'target' : stop ? 'stop' : 'timeout';
  return [i + 1, r.time, r.sign, 'checked', 20, 0, 100, bid, ask, time, (risk * 1e4).toFixed(10),
    0, 0, peak, stop, stop ? -1.25 : -.1, result, i === 1 ? time + 500 : stop,
    r.move, result, r.payoff, result, result, i === 1 ? r.move : stop ? -1 : -.1];
}
const rows = missed.map((r, i) => sample(r, i));

test('quote audit checks delay, spread units, risk direction and original stop overshoot', () => {
  const { all, rf2, skipped, long, short } = audit([csv(rows)]);
  assert.equal(all.n, 153);
  assert.equal(rf2.n, 46);
  assert.equal(skipped.n, 107);
  assert.equal(skipped.atNominalMs, 1);
  assert.equal(skipped.afterNominalMs, 106);
  assert.equal(skipped.atLeastOneSecond, 1);
  assert.deepEqual(skipped.delayMs, { median: 100, p95: 100, max: 29999 });
  assert.equal(skipped.spreadPips.median, 3);
  assert.equal(skipped.fixedStops, 1);
  assert.equal(skipped.totalStopOvershootR, .25);
  assert.equal(all.fixedStops, rf2.fixedStops + 1);
  assert.equal(long.n + short.n, 153);
  assert.equal(short.riskChanged, 0);
  for (const key of ['vsSignalBar', 'vsEntryBar']) {
    const { wider, equal, narrower } = skipped[key];
    assert.equal(wider + equal + narrower, 107);
    assert.ok(wider > 0);
  }
  assert.doesNotMatch(JSON.stringify(all), /entry_seconds|entry_ms|case_id|\bbid\b|\bask\b/);
});

test('identical retries and resolved failures are order independent', () => {
  const failed = change(change(rows[0], 'status', 'history_unavailable'), 'history_error', 4403);
  const retry = [csv([failed]), csv(rows.slice(35).reverse()), csv(rows.slice(0, 36))];
  assert.deepEqual(audit(retry), audit([csv(rows)]));
});

test('missing, conflicting, invalid, late or mismatched summaries cannot enter aggregates', () => {
  assert.throws(() => audit([csv(rows.slice(1))]), /107 checked/);
  assert.throws(() => audit([csv(rows), csv([change(rows[0], 'entry_ms', missed[0].time * 1000 + 10)])]),
    /Conflicting/);
  for (const [k, value] of [['entry_seconds', 0], ['side', 0], ['history_error', 4403],
    ['bars_attempted', 19], ['entry_ms', missed[0].time * 1000 + 30000],
    ['move_target_R', 100], ['risk_pips', 0]]) {
    assert.throws(() => audit([csv(rows.with(0, change(rows[0], k, value)))]), Error, k);
  }
  assert.throws(() => audit([csv(rows.with(0, sample(missed[0], 0, 30.5)))]), /price grid/);
});

test('CLI refuses incomplete coverage without emitting any rows', () => {
  const cmd = spawnSync(process.execPath, [require.resolve('./quote-audit.cjs')], { encoding: 'utf8' });
  assert.equal(cmd.status, 1);
  assert.equal(cmd.stdout, '');
  assert.match(cmd.stderr, /Quote audit stopped/);
});
