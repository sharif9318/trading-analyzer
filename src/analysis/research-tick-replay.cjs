'use strict';

// Exploratory quote replay only. It is deliberately disconnected from the
// preregistered GOLD# strategy and from the production backtest endpoints.
const LIMITATION =
  'First quote returned by the provider, not proof of complete history or an executable fill; commissions, slippage, liquidity and timeout exits are not modeled.';

function safeTime(value, field) {
  if (!Number.isSafeInteger(value) || value < 0) {
    throw new TypeError(`${field} must be a nonnegative safe integer in milliseconds`);
  }
  return value;
}

function positiveFinite(value, field) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new TypeError(`${field} must be a positive finite number`);
  }
  return value;
}

function identity(value, field) {
  if (typeof value !== 'string' || value.trim() === '') {
    throw new TypeError(`${field} must be a nonempty string`);
  }
  return value;
}

/**
 * Replay one hypothetical entry and stop/target exit on raw provider quotes.
 *
 * request.recordsKind is a caller assertion, not proof of completeness. In
 * particular, the project's one-sample-per-bucket spread table is not a raw
 * quote stream and must never be presented as one. An error-free provider
 * response still cannot prove that the provider's history has no gaps.
 * All timestamps must use the same broker clock and be in milliseconds.
 * decisionMs is when the signal was actually available, not merely the
 * scheduled candle boundary. This function does not validate signal creation.
 */
function replayTickWindow(input) {
  if (!input || typeof input !== 'object' || !input.request || !Array.isArray(input.ticks)) {
    throw new TypeError('A request descriptor and a raw tick array are required');
  }
  const request = input.request;
  identity(request.source, 'request.source');
  identity(request.server, 'request.server');
  identity(request.symbol, 'request.symbol');
  if (request.recordsKind !== 'raw-quote-updates') {
    throw new Error('Only a raw quote stream is supported; bucket samples are insufficient');
  }
  if (request.error !== 0) {
    throw new Error('Tick request was not reported successful');
  }

  const fromMs = safeTime(request.fromMs, 'request.fromMs');
  const throughMs = safeTime(request.throughMs, 'request.throughMs');
  const decisionMs = safeTime(input.decisionMs, 'decisionMs');
  const latencyMs = safeTime(input.latencyMs, 'latencyMs');
  const entryDeadlineMs = safeTime(input.entryDeadlineMs, 'entryDeadlineMs');
  const exitHorizonMs = safeTime(input.exitHorizonMs, 'exitHorizonMs');
  const earliestMs = safeTime(decisionMs + latencyMs, 'decisionMs + latencyMs');
  if (fromMs > decisionMs || throughMs < exitHorizonMs || throughMs < fromMs) {
    throw new Error('The reported request range must cover the entire replay window');
  }
  if (entryDeadlineMs <= earliestMs || exitHorizonMs < entryDeadlineMs) {
    throw new Error('The entry deadline and exit horizon must follow the decision');
  }
  if (input.direction !== 'long' && input.direction !== 'short') {
    throw new TypeError('direction must be long or short');
  }
  const stopDistance = positiveFinite(input.stopDistance, 'stopDistance');
  const targetDistance = positiveFinite(input.targetDistance, 'targetDistance');

  let previousMs = -1;
  for (const tick of input.ticks) {
    if (!tick || typeof tick !== 'object') throw new TypeError('Each tick must be an object');
    const timeMs = safeTime(tick.timeMs, 'tick.timeMs');
    if (timeMs < fromMs || timeMs > throughMs) throw new Error('Tick is outside the reported request range');
    if (timeMs <= previousMs) throw new Error('Tick order is reversed or ambiguous within one millisecond');
    positiveFinite(tick.bid, 'tick.bid');
    positiveFinite(tick.ask, 'tick.ask');
    if (tick.ask <= tick.bid) throw new Error('Every quote must have a positive spread');
    previousMs = timeMs;
  }

  // Equality is deliberately excluded: millisecond timestamps do not establish
  // whether a quote at the decision instant preceded or followed the decision.
  const entryIndex = input.ticks.findIndex(
    (tick) => tick.timeMs > earliestMs && tick.timeMs <= entryDeadlineMs,
  );
  const base = {
    purpose: 'exploratory-single-trade-quote-replay',
    source: request.source,
    server: request.server,
    symbol: request.symbol,
    direction: input.direction,
    decisionMs,
    latencyMs,
    reportedRequestRange: { fromMs, throughMs },
    limitation: LIMITATION,
  };
  if (entryIndex < 0) return { ...base, status: 'no-entry', entry: null, exit: null };

  const entryTick = input.ticks[entryIndex];
  const isLong = input.direction === 'long';
  const entryPrice = isLong ? entryTick.ask : entryTick.bid;
  const stopPrice = isLong ? entryPrice - stopDistance : entryPrice + stopDistance;
  const targetPrice = isLong ? entryPrice + targetDistance : entryPrice - targetDistance;
  if (
    !Number.isFinite(stopPrice) || stopPrice <= 0 ||
    !Number.isFinite(targetPrice) || targetPrice <= 0 ||
    (isLong && !(stopPrice < entryPrice && entryPrice < targetPrice)) ||
    (!isLong && !(targetPrice < entryPrice && entryPrice < stopPrice))
  ) {
    throw new Error('Stop and target prices must remain positive, finite, and distinct from entry');
  }
  const entry = { timeMs: entryTick.timeMs, price: entryPrice, quoteSide: isLong ? 'ask' : 'bid' };

  // A protective stop can be hit immediately by the entry quote's opposite
  // side when the spread is larger than the stop distance.
  for (let index = entryIndex; index < input.ticks.length; index++) {
    const tick = input.ticks[index];
    if (tick.timeMs > exitHorizonMs) break;
    const exitPrice = isLong ? tick.bid : tick.ask;
    const stopHit = isLong ? exitPrice <= stopPrice : exitPrice >= stopPrice;
    const targetHit = isLong ? exitPrice >= targetPrice : exitPrice <= targetPrice;
    if (stopHit || targetHit) {
      return {
        ...base,
        status: stopHit ? 'stop' : 'target',
        entry,
        stopPrice,
        targetPrice,
        exit: { timeMs: tick.timeMs, price: exitPrice, quoteSide: isLong ? 'bid' : 'ask' },
      };
    }
  }
  // No synthetic timeout close is invented when an exit was not observed.
  return { ...base, status: 'open-at-horizon', entry, stopPrice, targetPrice, exit: null };
}

module.exports = { replayTickWindow };
