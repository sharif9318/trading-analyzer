import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { SpreadObservationEntity } from '../market-data/entities/spread-observation.entity';
import { summarizeSpreadObservations } from './spreads';

@Injectable()
export class SpreadCalibrationService {
  constructor(
    @InjectRepository(SpreadObservationEntity)
    private readonly spreads: Repository<SpreadObservationEntity>,
  ) {}

  async report(timeframe: string, minimumSamples: number) {
    const rows = await this.spreads.find({
      where: {
        timeframe,
      },
      select: {
        symbol: true,
        bid: true,
        ask: true,
        observedAtMsc: true,
        ingestionKind: true,
      },
      order: { observedAtMsc: 'ASC' },
    });
    const grouped = new Map<string, typeof rows>();
    for (const row of rows) {
      const group = grouped.get(row.symbol) ?? [];
      group.push(row);
      grouped.set(row.symbol, group);
    }

    return {
      generatedAt: new Date().toISOString(),
      timeframe,
      costModel: 'mixed-observed-and-reconstructed-spread-bps',
      sampleSemantics:
        'combined samples can include multiple kinds per bucket and do not establish entry-time coverage',
      symbols: [...grouped.entries()].map(([symbol, observations]) => {
        const live = observations.filter((row) => row.ingestionKind === 'live');
        const historicalTick = observations.filter(
          (row) => row.ingestionKind === 'historical-tick',
        );
        const historicalBar = observations.filter(
          (row) => row.ingestionKind === 'historical-bar',
        );
        const other = observations.filter(
          (row) =>
            row.ingestionKind !== 'live' &&
            row.ingestionKind !== 'historical-tick' &&
            row.ingestionKind !== 'historical-bar',
        );
        const summarize = (rows: typeof observations) =>
          summarizeSpreadObservations(
            rows.map((row) => ({
              symbol,
              bid: row.bid,
              ask: row.ask,
              observedAt: Math.floor(Number(row.observedAtMsc) / 1000),
            })),
            minimumSamples,
          );
        return {
          symbol,
          samplesByIngestionKind: {
            live: live.length,
            historicalTick: historicalTick.length,
            historicalBar: historicalBar.length,
            other: other.length,
          },
          byIngestionKind: {
            live: summarize(live),
            historicalTick: summarize(historicalTick),
            historicalBar: summarize(historicalBar),
            other: summarize(other),
          },
          // Preserve combined fields for consumers, but label their mixed
          // provenance above and expose source-specific summaries alongside.
          ...summarize(observations),
        };
      }),
    };
  }
}
