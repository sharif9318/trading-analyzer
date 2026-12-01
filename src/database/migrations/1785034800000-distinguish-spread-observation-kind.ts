import { MigrationInterface, QueryRunner } from 'typeorm';

/** Keep separately sourced observations without deleting existing records. */
export class DistinguishSpreadObservationKind1785034800000
  implements MigrationInterface
{
  name = 'DistinguishSpreadObservationKind1785034800000';

  async up(queryRunner: QueryRunner): Promise<void> {
    // Add the new constraint first: at no point is deduplication absent.
    await queryRunner.query(`
      ALTER TABLE "spread_observations"
      ADD CONSTRAINT "uq_spread_observation_bucket_kind"
      UNIQUE ("source", "server", "symbol", "timeframe", "bucket_open_time", "ingestion_kind")
    `);
    await queryRunner.query(`
      ALTER TABLE "spread_observations"
      DROP CONSTRAINT "uq_spread_observation_bucket"
    `);
  }

  async down(queryRunner: QueryRunner): Promise<void> {
    // Reverting must never delete observations. If different kinds now share
    // a bucket, PostgreSQL rejects the old constraint and leaves the new one
    // in place. An operator must resolve that conflict explicitly.
    await queryRunner.query(`
      ALTER TABLE "spread_observations"
      ADD CONSTRAINT "uq_spread_observation_bucket"
      UNIQUE ("source", "server", "symbol", "timeframe", "bucket_open_time")
    `);
    await queryRunner.query(`
      ALTER TABLE "spread_observations"
      DROP CONSTRAINT "uq_spread_observation_bucket_kind"
    `);
  }
}
