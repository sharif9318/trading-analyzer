'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { inspectQuoteWindow } = require('../src/analysis/inspect-research-quote-window.cjs');

function capture() {
  return {
    format: 'mt5-raw-quote-window-v1',
    request: { source: 'XM-MT5', server: 'XMGlobal-MT5 5', symbol: 'GOLD', recordsKind: 'raw-quote-updates',
      copyMode: 'COPY_TICKS_INFO', error: 0, fromMs: 1800000, throughMs: 1829999 },
    metadata: { barOpenMs: 1800000, barOpenPrice: 3600, chartPriceBasis: 'bid', tickCount: 2,
      sameTimestampPairs: 0, replayIneligibleQuotes: 0 },
    ticks: [{ timeMs: 1800088, bid: 3600, ask: 3600.5, flags: 6 },
      { timeMs: 1800200, bid: 3600.1, ask: 3600.6, flags: 2 }],
  };
}

test('summarizes returned quote timing without producing profitability', () => {
  const result = inspectQuoteWindow(capture());
  assert.equal(result.ticksReturned, 2);
  assert.equal(result.firstReturnedDelayMs, 88);
  assert.equal(result.firstReturnedBidMatchesBarOpen, true);
  assert.equal(result.passesQuoteSequenceChecks, true);
  assert.match(result.limitation, /does not prove complete history/);
  assert.ok(!Object.keys(result).some((key) => /profit|pnl|netR/i.test(key)));
});

test('last-price bars are not incorrectly compared with bid open', () => {
  const data = capture(); data.metadata.chartPriceBasis = 'last';
  assert.equal(inspectQuoteWindow(data).firstReturnedBidMatchesBarOpen, null);
});

test('same-millisecond quotes are preserved but fail replay sequence checks', () => {
  const data = capture(); data.ticks[1].timeMs = data.ticks[0].timeMs; data.metadata.sameTimestampPairs = 1;
  const result = inspectQuoteWindow(data);
  assert.equal(result.sameMillisecondPairs, 1);
  assert.equal(result.passesQuoteSequenceChecks, false);
});

test('zero-spread quotes remain visible but are ineligible for the current replay', () => {
  const data = capture(); data.ticks[1].ask = data.ticks[1].bid; data.metadata.replayIneligibleQuotes = 1;
  const result = inspectQuoteWindow(data);
  assert.equal(result.replayIneligibleQuotes, 1);
  assert.equal(result.passesQuoteSequenceChecks, false);
});

test('empty successful windows are reported without inventing a quote', () => {
  const data = capture(); data.ticks = []; data.metadata.tickCount = 0;
  const result = inspectQuoteWindow(data);
  assert.equal(result.firstReturnedDelayMs, null);
  assert.equal(result.passesQuoteSequenceChecks, false);
});

test('rejects provider errors, wrong identity, malformed or bucket-only captures', () => {
  for (const [field, value] of [['error', 4403], ['server', 'XMGlobal-MT5 9'], ['recordsKind', 'one-per-bucket']]) {
    const data = capture(); data.request[field] = value;
    assert.throws(() => inspectQuoteWindow(data), /identity|copy mode|provider error/);
  }
  assert.throws(() => inspectQuoteWindow({}), /complete raw quote window/);
});

test('rejects truncation, inconsistent metadata, reversed and outside ticks', () => {
  let data = capture(); data.metadata.tickCount = 3;
  assert.throws(() => inspectQuoteWindow(data), /tick count/);
  data = capture(); data.metadata.sameTimestampPairs = 1;
  assert.throws(() => inspectQuoteWindow(data), /quality counts/);
  data = capture(); data.ticks[1].timeMs = 1800001;
  assert.throws(() => inspectQuoteWindow(data), /reversed/);
  data = capture(); data.ticks[1].timeMs = 1830000;
  assert.throws(() => inspectQuoteWindow(data), /outside/);
});

test('rejects oversized windows and non-finite numbers', () => {
  let data = capture(); data.request.throughMs = data.request.fromMs + 300000;
  assert.throws(() => inspectQuoteWindow(data), /exceeds five minutes/);
  data = capture(); data.ticks[0].bid = Infinity;
  assert.throws(() => inspectQuoteWindow(data), /prices or flags/);
});

test('the CLI accepts a finalized UTF-8 capture and rejects partial files', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'quote-inspection-'));
  try {
    const finalFile = path.join(root, 'capture.json');
    const partial = path.join(root, 'capture.partial');
    const cli = path.join(__dirname, '..', 'src', 'analysis', 'inspect-research-quote-window.cjs');
    fs.writeFileSync(finalFile, `\uFEFF${JSON.stringify(capture())}`);
    fs.writeFileSync(partial, JSON.stringify(capture()));
    const output = JSON.parse(execFileSync(process.execPath, [cli, finalFile], { encoding: 'utf8' }));
    assert.equal(output.ticksReturned, 2);
    assert.throws(() => execFileSync(process.execPath, [cli, partial], { stdio: 'pipe' }), /Command failed/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
