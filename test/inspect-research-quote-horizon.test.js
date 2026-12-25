'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { inspectQuoteHorizon, compareOverlappingWindow } = require('../src/analysis/inspect-research-quote-horizon.cjs');

const start = 1796048100000;
const bar = 900000;
function fixture() {
  const chunks = Array.from({ length: 20 }, (_, i) => {
    const fromMs = start + i * bar;
    return { fromMs, throughMs: fromMs + bar - 1, copyError: 0, tickCount: 2,
      ticks: [
        { timeMs: fromMs + 88, bid: 3600, ask: 3600.5, flags: 6 },
        { timeMs: fromMs + 200, bid: 3600.1, ask: 3600.6, flags: 2 },
      ] };
  });
  return { format: 'mt5-raw-quote-horizon-v1',
    request: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', recordsKind: 'raw-quote-updates', copyMode: 'COPY_TICKS_INFO', error: 0, fromMs: start, throughMs: start + 20 * bar - 1 },
    metadata: { barOpenMs: start, barOpenPrice: 3600, chartPriceBasis: 'bid', barCount: 20, barOpenLabelsMs: chunks.map(c => c.fromMs) },
    chunks, summary: { tickCount: 40, sameTimestampPairs: 0, replayIneligibleQuotes: 0 } };
}

test('inspects 20 contiguous quote chunks without calculating a trading result', () => {
  const result = inspectQuoteHorizon(fixture());
  assert.equal(result.bars, 20);
  assert.equal(result.ticksReturned, 40);
  assert.equal(result.firstReturnedDelayMs, 88);
  assert.equal(result.firstReturnedBidMatchesBarOpen, true);
  assert.equal(result.maximumInterQuoteGapMs, bar - 112);
  assert.equal(result.passesQuoteSequenceChecks, true);
  assert.equal(result.passesEntryAlignmentChecks, true);
  assert.ok(!('pnl' in result) && !('signal' in result));
});

test('does not compare a Last-based candle to the bid', () => {
  const data = fixture(); data.metadata.chartPriceBasis = 'last';
  const result = inspectQuoteHorizon(data);
  assert.equal(result.firstReturnedBidMatchesBarOpen, null);
  assert.equal(result.passesEntryAlignmentChecks, false);
});

test('retains duplicate milliseconds and unusable spreads as replay-ineligible evidence', () => {
  const data = fixture();
  data.chunks[0].ticks[1].timeMs = start + 88;
  data.chunks[1].ticks[0].ask = 3600;
  data.summary.sameTimestampPairs = 1; data.summary.replayIneligibleQuotes = 1;
  const result = inspectQuoteHorizon(data);
  assert.equal(result.ticksReturned, 40);
  assert.equal(result.sameMillisecondPairs, 1);
  assert.equal(result.replayIneligibleQuotes, 1);
  assert.equal(result.passesQuoteSequenceChecks, false);
});

test('rejects reported provider errors even with positive tick counts', () => {
  for (const mutate of [d => { d.request.error = 4403; }, d => { d.chunks[5].copyError = 4403; }]) {
    const data = fixture(); mutate(data); assert.throws(() => inspectQuoteHorizon(data));
  }
});

test('rejects missing chunks, empty requests, bad counts, and discontinuous bar labels', () => {
  const mutations = [
    d => d.chunks.pop(),
    d => { d.chunks[4].ticks = []; d.chunks[4].tickCount = 0; },
    d => { d.chunks[1].tickCount = 3; },
    d => { d.summary.tickCount = 39; },
    d => { d.metadata.barOpenLabelsMs[3] += bar; },
    d => { d.chunks[2].fromMs += 1; },
  ];
  for (const mutate of mutations) { const data = fixture(); mutate(data); assert.throws(() => inspectQuoteHorizon(data)); }
});

test('rejects out-of-range, reversed, non-finite or unsafe quote evidence', () => {
  const mutations = [
    d => { d.chunks[0].ticks[0].timeMs = start - 1; },
    d => { d.chunks[0].ticks[1].timeMs = start + 1; },
    d => { d.chunks[0].ticks[0].bid = Infinity; },
    d => { d.chunks[0].ticks[0].flags = -1; },
    d => { d.request.fromMs = Number.MAX_SAFE_INTEGER + 1; },
    d => { d.request.server = 'XMGlobal-MT5 9'; },
  ];
  for (const mutate of mutations) { const data = fixture(); mutate(data); assert.throws(() => inspectQuoteHorizon(data)); }
});

test('compares the overlapping earlier capture and reports differences without leaking quotes', () => {
  const horizon = fixture();
  const window = {
    format: 'mt5-raw-quote-window-v1',
    request: { ...horizon.request, throughMs: start + 29999 },
    metadata: { barOpenMs: start, barOpenPrice: 3600, chartPriceBasis: 'bid', tickCount: 2,
      sameTimestampPairs: 0, replayIneligibleQuotes: 0 },
    ticks: horizon.chunks[0].ticks.map(t => ({ ...t })),
  };
  let result = compareOverlappingWindow(horizon, window);
  assert.deepEqual([result.sameSequence, result.firstDifferenceIndex, result.horizonQuotesInOverlap], [true, null, 2]);
  window.ticks[1].ask = 3600.7;
  result = compareOverlappingWindow(horizon, window);
  assert.equal(result.sameSequence, false); assert.equal(result.firstDifferenceIndex, 1);
  assert.ok(!('ticks' in result));
  window.metadata.chartPriceBasis = 'last';
  assert.throws(() => compareOverlappingWindow(horizon, window), /does not match/);
});

test('CLI accepts UTF-8 BOM on a finalized capture and refuses partial or oversize files', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'quote-horizon-test-'));
  try {
    const cli = path.join(__dirname, '../src/analysis/inspect-research-quote-horizon.cjs');
    const valid = path.join(dir, 'test.json'); fs.writeFileSync(valid, '\ufeff' + JSON.stringify(fixture()));
    const pass = spawnSync(process.execPath, [cli, valid], { encoding: 'utf8' });
    assert.equal(pass.status, 0, pass.stderr); assert.equal(JSON.parse(pass.stdout).ticksReturned, 40);
    const partial = path.join(dir, 'test.partial'); fs.writeFileSync(partial, '{}');
    assert.notEqual(spawnSync(process.execPath, [cli, partial]).status, 0);
    const huge = path.join(dir, 'huge.json'); const fd = fs.openSync(huge, 'w'); fs.ftruncateSync(fd, 32 * 1024 * 1024 + 1); fs.closeSync(fd);
    assert.notEqual(spawnSync(process.execPath, [cli, huge]).status, 0);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});
