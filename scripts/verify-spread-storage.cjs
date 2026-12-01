'use strict';

// Integration test for a NEW disposable local database only. The companion
// shell script starts and removes a separate PostgreSQL container.
require('reflect-metadata');
const assert = require('node:assert/strict');
const { DataSource } = require('typeorm');
const { MarketCandleEntity } = require('../dist/market-data/entities/market-candle.entity');
const { SpreadObservationEntity } = require('../dist/market-data/entities/spread-observation.entity');
const { MarketDataService } = require('../dist/market-data/market-data.service');
const { BacktestService } = require('../dist/analysis/backtest.service');
const { SpreadCalibrationService } = require('../dist/analysis/spread-calibration.service');
const { CreateMarketCandles1784340000000 } = require('../dist/database/migrations/1784340000000-create-market-candles');
const { AddHistoricalIngestion1784343600000 } = require('../dist/database/migrations/1784343600000-add-historical-ingestion');
const { CreateSpreadObservations1784682000000 } = require('../dist/database/migrations/1784682000000-create-spread-observations');
const { DistinguishSpreadObservationKind1785034800000 } = require('../dist/database/migrations/1785034800000-distinguish-spread-observation-kind');

async function main() {
  const target = process.env.SPREAD_STORAGE_TEST_DATABASE_URL;
  if (!target || process.env.SPREAD_STORAGE_TEST_CONFIRM !== 'DISPOSABLE_ONLY') {
    throw new Error('Use the companion isolated-container test script.');
  }
  const parsed = new URL(target);
  if (parsed.hostname !== '127.0.0.1' || parsed.pathname !== '/ta_spread_storage_test') {
    throw new Error('Refusing to use anything except the disposable local test database.');
  }
  const dataSource = new DataSource({
    type: 'postgres', url: target, synchronize: false, migrationsRun: false,
    entities: [MarketCandleEntity, SpreadObservationEntity],
  });
  await dataSource.initialize();
  const runner = dataSource.createQueryRunner();
  await runner.connect();
  try {
    const existing = await runner.query(`
      SELECT to_regclass('public.market_candles') AS candles,
             to_regclass('public.spread_observations') AS spreads
    `);
    if (existing[0].candles || existing[0].spreads) {
      throw new Error('Test database is not empty; refusing to continue.');
    }
    await new CreateMarketCandles1784340000000().up(runner);
    await new AddHistoricalIngestion1784343600000().up(runner);
    await new CreateSpreadObservations1784682000000().up(runner);

    const source = 'XM-MT5';
    const server = 'isolated-test-server';
    const symbol = 'GOLD#';
    const timeframe = 'PERIOD_M15';
    const bucket = 1700000100;
    for (const time of [bucket, bucket + 900, bucket + 2700]) {
      await runner.query(`
        INSERT INTO market_candles
          (source, server, symbol, timeframe, open_time, open, high, low,
           close, tick_volume, batch_generated_at, ingestion_kind)
        VALUES ($1, $2, $3, $4, $5, 2000, 2001, 1999, 2000, 10, $5, 'historical')
      `, [source, server, symbol, timeframe, time]);
    }
    await runner.query(`
      INSERT INTO spread_observations
        (source, server, symbol, timeframe, bucket_open_time, observed_at_msc,
         bid, ask, spread_bps, batch_generated_at, ingestion_kind)
      VALUES ($1, $2, $3, $4, $5, $6, 2000, 2001, 4.99875, $5, 'historical-bar')
    `, [source, server, symbol, timeframe, bucket, bucket * 1000]);
    const before = await runner.query('SELECT id FROM spread_observations');
    const candles = dataSource.getRepository(MarketCandleEntity);
    const spreads = dataSource.getRepository(SpreadObservationEntity);
    const market = new MarketDataService(candles, spreads, null, null, null, { find: async () => [] }, dataSource);
    const batch = (time, delay) => ({
      source, server, symbol, timeframe, generatedAt: time + 3600,
      observations: [{ bucketOpenTime: time, tickTimeMsc: time * 1000 + delay, bid: 2000, ask: 2001 }],
    });

    // The old uniqueness key suppresses a real tick when a bar is already stored.
    assert.equal((await market.backfillSpreads(batch(bucket, 100))).inserted, 0);
    const migration = new DistinguishSpreadObservationKind1785034800000();
    await migration.up(runner);
    assert.equal((await market.backfillSpreads(batch(bucket, 100))).inserted, 1);
    assert.equal((await market.backfillSpreads(batch(bucket, 100))).duplicates, 1);
    assert.equal((await market.backfillSpreads(batch(bucket + 900, 0))).inserted, 1);
    assert.equal((await market.backfillSpreads(batch(bucket + 1800, 0))).inserted, 1);
    const zeroSpread = batch(bucket + 2700, 0);
    zeroSpread.observations[0].ask = zeroSpread.observations[0].bid;
    assert.equal((await market.backfillSpreads(zeroSpread)).inserted, 1);
    const after = await runner.query('SELECT id, ingestion_kind FROM spread_observations ORDER BY ingestion_kind');
    assert.equal(after.length, 5);
    assert.ok(after.some((row) => row.id === before[0].id && row.ingestion_kind === 'historical-bar'));

    // One bar and one tick in the same bucket count once; an orphan spread does
    // not count toward the three existing candles, nor does a zero spread.
    const preflight = await market.researchPreflight({ accountBalance: 60 });
    const gold = preflight.instruments.find((row) => row.symbol === symbol);
    const m15 = gold.history.find((row) => row.timeframe === timeframe);
    assert.equal(m15.candleCount, 3);
    assert.equal(m15.spreadCount, 2);
    assert.equal(m15.spreadCoveragePercent, 66.6667);
    assert.equal(preflight.evidenceScope.entryTimeSpreadCoverage, 'not-evaluated');

    const calibration = await new SpreadCalibrationService(spreads).report(timeframe, 1);
    const calibratedGold = calibration.symbols.find((row) => row.symbol === symbol);
    assert.equal(calibratedGold.samplesByIngestionKind.historicalTick, 4);
    assert.equal(calibratedGold.samplesByIngestionKind.historicalBar, 1);
    assert.equal(calibratedGold.byIngestionKind.historicalTick.samples, 4);
    assert.equal(calibratedGold.byIngestionKind.historicalBar.samples, 1);

    // A coexisting bar must never be used to evade the strict timestamp guard.
    const backtests = new BacktestService(candles, spreads);
    const costs = await backtests.buildHistoricalCostResolver(symbol, source, server, [
      { openTime: bucket }, { openTime: bucket + 2700 },
    ]);
    assert.throws(() => costs.resolver(bucket), /timestamp-safe/);
    assert.equal(costs.resolver(bucket + 900).source, 'historical-spread');

    // A rollback with coexistence must fail without deleting either record.
    await assert.rejects(() => migration.down(runner), /duplicate|unique/i);
    assert.equal((await runner.query('SELECT COUNT(*)::int AS n FROM spread_observations'))[0].n, 5);
    const constraints = await runner.query(`
      SELECT conname FROM pg_constraint
      WHERE conrelid = 'spread_observations'::regclass AND contype = 'u'
    `);
    assert.ok(constraints.some((row) => row.conname === 'uq_spread_observation_bucket_kind'));

    // Delete only in this throwaway test database so a non-conflicting rollback
    // can be checked as well. No other database is accessed by this test.
    await runner.query(`
      DELETE FROM spread_observations
      WHERE bucket_open_time = $1 AND ingestion_kind = 'historical-tick'
    `, [bucket]);
    await migration.down(runner);
    const restored = await runner.query(`
      SELECT conname FROM pg_constraint
      WHERE conrelid = 'spread_observations'::regclass AND contype = 'u'
    `);
    assert.ok(restored.some((row) => row.conname === 'uq_spread_observation_bucket'));
    assert.equal((await market.backfillSpreads(batch(bucket, 100))).inserted, 0);
    process.stdout.write('PASS: storage coexistence, deduplication, aligned coverage, strict timing, and safe rollback\n');
  } finally {
    await runner.release();
    await dataSource.destroy();
  }
}

main().catch((error) => {
  process.stderr.write(`Spread storage integration test failed: ${error.stack || error.message}\n`);
  process.exitCode = 1;
});
