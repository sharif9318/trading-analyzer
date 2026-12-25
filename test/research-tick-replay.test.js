'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { replayTickWindow } = require('../src/analysis/research-tick-replay.cjs');

function input(overrides = {}) {
  return {
    request: {
      source: 'demo-provider', server: 'demo-server', symbol: 'demo-symbol',
      recordsKind: 'raw-quote-updates', error: 0, fromMs: 900000, throughMs: 2000000,
    },
    decisionMs: 1000000, latencyMs: 0, entryDeadlineMs: 1100000, exitHorizonMs: 1900000,
    direction: 'long', stopDistance: 1, targetDistance: 2,
    ticks: [
      { timeMs: 999999, bid: 99, ask: 99.2 },
      { timeMs: 1000000, bid: 99.5, ask: 99.7 },
      { timeMs: 1000001, bid: 100, ask: 100.2 },
      { timeMs: 1003000, bid: 102.3, ask: 102.5 },
    ],
    ...overrides,
  };
}

test('long entry waits until after the decision and exits on the bid', () => {
  const result = replayTickWindow(input());
  assert.equal(result.status, 'target');
  assert.deepEqual(result.entry, { timeMs: 1000001, price: 100.2, quoteSide: 'ask' });
  assert.deepEqual(result.exit, { timeMs: 1003000, price: 102.3, quoteSide: 'bid' });
});

test('short stop uses the first triggering ask, including a gap beyond the stop', () => {
  const result = replayTickWindow(input({
    direction: 'short',
    ticks: [{ timeMs: 1000001, bid: 100, ask: 100.2 }, { timeMs: 1002000, bid: 101.2, ask: 101.4 }],
  }));
  assert.equal(result.status, 'stop');
  assert.equal(result.entry.price, 100);
  assert.equal(result.stopPrice, 101);
  assert.equal(result.exit.price, 101.4);
  assert.equal(result.exit.quoteSide, 'ask');
});

test('short target is evaluated on ask rather than bid', () => {
  const result = replayTickWindow(input({
    direction: 'short',
    ticks: [{ timeMs: 1000001, bid: 100, ask: 100.2 }, { timeMs: 1002000, bid: 97.5, ask: 97.8 }],
  }));
  assert.equal(result.status, 'target');
  assert.equal(result.exit.price, 97.8);
  assert.equal(result.exit.quoteSide, 'ask');
});

test('entry latency excludes earlier and same-millisecond quotes', () => {
  const result = replayTickWindow(input({ latencyMs: 1 }));
  assert.equal(result.entry.timeMs, 1003000);
  assert.equal(result.status, 'open-at-horizon');
  assert.equal(result.exit, null);
});

test('the deadline is inclusive, while a quote after it produces no entry', () => {
  const result = replayTickWindow(input({ entryDeadlineMs: 1000001 }));
  // The first post-decision quote is exactly at the allowed deadline.
  assert.equal(result.entry.timeMs, 1000001);
  const noEntry = replayTickWindow(input({ ticks: [{ timeMs: 1100001, bid: 100, ask: 100.2 }] }));
  assert.equal(noEntry.status, 'no-entry');
  assert.equal(noEntry.entry, null);
});

test('the opposite side of the entry quote can immediately trigger a tight stop', () => {
  const result = replayTickWindow(input({ stopDistance: 0.1 }));
  assert.equal(result.status, 'stop');
  assert.equal(result.exit.timeMs, result.entry.timeMs);
  assert.equal(result.exit.price, 100);
});

test('reported timeouts and bucket-only samples are rejected', () => {
  const base = input();
  assert.throws(() => replayTickWindow({ ...base, request: { ...base.request, error: 4403 } }), /not reported successful/);
  assert.throws(() => replayTickWindow({ ...base, request: { ...base.request, recordsKind: 'one-per-bucket' } }), /bucket samples/);
});

test('incomplete reported windows, unsafe timestamps, and bad prices are rejected', () => {
  const base = input();
  assert.throws(() => replayTickWindow({ ...base, request: { ...base.request, throughMs: 1899999 } }), /entire replay window/);
  assert.throws(() => replayTickWindow({ ...base, decisionMs: Number.MAX_SAFE_INTEGER + 1 }), /safe integer/);
  assert.throws(() => replayTickWindow({ ...base, ticks: [{ timeMs: 1000001, bid: 100, ask: 99 }] }), /positive spread/);
  assert.throws(() => replayTickWindow({ ...base, ticks: [{ timeMs: 1000001, bid: 100, ask: 100 }] }), /positive spread/);
  assert.throws(() => replayTickWindow({ ...base, ticks: [{ timeMs: 1000001, bid: NaN, ask: 100 }] }), /finite/);
  assert.throws(() => replayTickWindow({ ...base, stopDistance: Number.MIN_VALUE }), /distinct from entry/);
  assert.throws(() => replayTickWindow({ ...base, ticks: [{ timeMs: 2000001, bid: 100, ask: 100.2 }] }), /outside/);
});

test('reversed or same-millisecond quotes are rejected rather than reordered', () => {
  const quote = { timeMs: 1000001, bid: 100, ask: 100.2 };
  assert.throws(() => replayTickWindow(input({ ticks: [quote, { ...quote }] })), /ambiguous/);
  assert.throws(() => replayTickWindow(input({ ticks: [quote, { ...quote, timeMs: 1000000 }] })), /reversed/);
});

test('no stop or target by the horizon remains unresolved', () => {
  const result = replayTickWindow(input({ ticks: [{ timeMs: 1000001, bid: 100, ask: 100.2 }] }));
  assert.equal(result.status, 'open-at-horizon');
  assert.equal(result.exit, null);
  assert.match(result.limitation, /not proof of complete history/);
});
