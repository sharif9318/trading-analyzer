'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { snapshot, summarize } = require('./report-153.cjs');
const { missed } = snapshot();
const fields = QuoteCoverage.header.split(',');
const csv = (...rows) => [QuoteCoverage.header, ...rows.map(row => row.join(','))].join('\r\n');
function change(row, key, value) {
  return row.with(fields.indexOf(key), value);
}
function sample(id, result = 'target') {
  const r = missed[id - 1];
  const bid = r.open, ask = bid + .00001, t = r.time * 1000 + 12;
  const risk = Math.max(.75 * r.atr, r.sign * ((r.sign > 0 ? ask : bid) - r.boundary));
  const stop = result === 'stop' ? t + 500 : 0;
  const mark = stop ? -1.2 : .25;
  const hit = result === 'target';
  return [id, r.time, r.sign, 'checked', 20, 0, 150, bid, ask, t, (risk * 1e4).toFixed(10),
    0, 0, hit ? 3 : .4, stop, mark, result, hit ? t + 200 : stop, r.move, result, r.payoff,
    result, result, hit ? r.move : stop ? -1 : mark];
}

test('no exports keeps all skipped outcomes unknown and the candle estimate separate', () => {
  const { quotes, rules, skippedCandleProxy, takeAll153 } = summarize();
  assert.equal(quotes.checked, 46);
  assert.equal(quotes.unknown, 107);
  assert.deepEqual(quotes.totalHitBounds, [14, 121]);
  assert.deepEqual(skippedCandleProxy, { targets: 22, ambiguous: 3 });
  assert.deepEqual(rules.Forest.recallAllQuoteBounds, [14 / 121, 1]);
  assert.deepEqual(rules.Forest.recallAllCandleBounds, [14 / 39, 14 / 36]);
  assert.equal(rules.Expanded.recallWithinForest, 11 / 14);
  assert.equal(rules.Expanded.scaledNetR.toFixed(2), '1.18');
  assert.equal(rules.Expanded.scaledMaxDrawdownR.toFixed(2), '12.18');
  assert.equal(takeAll153, null);
});

test('partial batches and successful retries are order independent and never double count', () => {
  const failed = sample(2);
  failed[3] = 'history_unavailable';
  failed[5] = 4403;
  for (const i of [7,8,9,10,13,14,15,16,17,19,21,22,23]) failed[i] = '';
  const partial = csv(sample(1), failed);
  const pending = summarize([partial]);
  assert.equal(pending.quotes.unknown, 106);
  assert.equal(pending.quotes.skipped.casesWithFailedAttempt, 1);
  assert.equal(pending.quotes.skipped.unresolvedIds[0], 2);
  const retry = csv(sample(2, 'timeout'), sample(3, 'stop'), sample(1));
  const report = summarize([partial, retry]);
  assert.deepEqual(report, summarize([retry, partial]));
  assert.equal(report.quotes.unknown, 104);
  assert.equal(report.quotes.skipped.timeouts, 1);
  assert.equal(report.quotes.skipped.stops, 1);
  assert.deepEqual(report.rules.Agreement.recallAllQuoteBounds, [5 / 119, 5 / 15]);
  assert.equal(report.takeAll153, null);
});

test('wrong identities, assignment changes, incomplete history and conflicts fail closed', () => {
  const first = sample(1);
  for (const key of ['case_id','entry_seconds','side','move_target_R','payoff_target_R',
    'agreement','expanded','history_error','baseline_trigger_ms']) {
    const wrong = key === 'side' ? -first[2] : -1;
    assert.throws(() => summarize([csv(change(first, key, wrong))]), Error, key);
  }
  assert.throws(() => summarize([csv(first), csv(sample(1, 'timeout'))]), /Conflicting/);
  assert.throws(() => summarize([csv(first, first)]));
  assert.throws(() => summarize([csv(sample(4, 'timeout').slice(0, -1))]));
});

test('complete coverage uses timeout marks and stop overshoot, keeping the original filters fixed', () => {
  const rows = missed.map((_, i) => sample(i + 1, i === 0 ? 'stop' : 'timeout'));
  const report = summarize([csv(...rows.slice(60)), csv(...rows.slice(0, 60))]);
  assert.equal(report.quotes.checked, 153);
  assert.equal(report.takeAll153.taken, 153);
  assert.equal(report.takeAll153.hits, 14);
  assert.deepEqual(report.rules.Forest.recallAllQuoteBounds, [1, 1]);
  assert.equal(report.rules['Follow-through'].taken, 15);
  for (const key of ['fixedNetR', 'scaledNetR']) {
    const expected = report.rules.Forest[key] + 106 * (.25 - .05) - 1.2 - .05;
    assert.ok(Math.abs(report.takeAll153[key] - expected) < 1e-9);
  }
});
