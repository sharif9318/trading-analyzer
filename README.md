# Trading Analyzer — Phase 5.8B.1

This is a read-only XM MetaTrader 5 to NestJS market-data pipeline. The live EA
publishes newly closed candles, a separate MT5 script imports history, and
PostgreSQL stores both durably with database-level duplicate protection.
The quality engine learns each series' recurring weekly session slots and
detects in-session gaps without treating normal weekend closures as missing.

There is no order placement, position sizing, OpenAI call, or real-money
trading code in this phase.

Phase 5 adds a deterministic research backtest. It is a fixed baseline for
falsification, not a recommendation engine. Phase 5.2 adds idempotent
historical XM tick-spread backfill so execution-cost research does not depend
on waiting weeks for live samples. Phase 5.3 originally matched costs by M15
entry bucket and used a full-window fallback. That matching has been replaced
by the conservative timestamp gate described below.
Phase 5.4 adds Strategy V2A as a separate confirmation hypothesis while
preserving V1 unchanged as the rejected baseline.
Phase 5.5 adds an independent MetaTrader economic-calendar dataset, integrity
gate, and audit API. Events are not yet allowed to filter trades or generate
signals. Phase 5.5.2 records irrecoverable MT5 calendar timeouts as explicit
coverage gaps. Phase 5.5.3 narrows per-event timeouts to the exact failing
MetaQuotes event ID, imports the other events from the same day, and continues
without presenting partial coverage as complete.
Phase 5.6 adds an isolated Trading Economics calendar adapter after systematic
MetaTrader calendar-service timeouts made the native historical source
unusable. The adapter stores UTC schedules, event identity, and importance
only. It does not import mutable actual, previous, or forecast values and does
not connect events to a strategy.
Phase 5.7 freezes calendar research as dormant and adds a preregistered,
gold-only session-volatility breakout. This hypothesis uses M15 price data and
historical spread costs only; it shares no entry filter with the rejected
trend-pullback family.
Phase 5.8A begins the preregistered diversified daily trend experiment. It does
not run a partial backtest. It first captures the broker's exact instrument
catalog, contract fields, current quote, and swap specification, and adds D1
history import. The eventual portfolio test remains blocked until at least 20
eligible instruments across three asset classes have adequate D1 coverage and
an auditable financing-cost treatment.
Phase 5.8B freezes the 27-symbol research universe and collects M15, H1, and D1
history from 2020 onward. Each historical bar carries MT5's broker-reported
spread, so cost coverage no longer requires a multi-year raw-tick download.
It also records minimum lot, lot step, broker-calculated minimum margin, and
the account-currency loss of a 1% adverse move at minimum volume. A strict
preflight endpoint blocks research when any required price, spread, or
execution evidence is missing.
Phase 5.8B.1 corrects the M15 importer after the terminal bar limit blocked
most requests at the 2020 boundary. The importer now refuses to start when
`TERMINAL_MAXBARS` cannot cover the fixed date range, reads the broker's first
server date, and logs the actual first imported candle. The unchanged preflight
still rejects a series whose broker coverage genuinely starts too late.

## Phase 5.8B.1: resume failed M15 series

If the first Phase 5.8B run completed 56 series and failed 25:

1. In MT5, open `Tools > Options > Charts`.
2. Set `Max bars in chart` to `Unlimited`.
3. Click OK and fully restart MT5; this setting requires a restart.
4. Copy and compile the corrected `mt5/ResearchHistoryBackfill.mq5`.
5. Run it with:

- `StartTime`: `2020.01.01 00:00`;
- `EndTime`: `0`;
- `IncludeM15`: `true`;
- `IncludeH1`: `false`;
- `IncludeD1`: `false`;
- `BatchSize`: `200`;
- `RequestDelayMs`: `50`.

Existing candles are protected by the database uniqueness constraint, so the
two previously completed M15 series can be resent safely. The script reports
the actual first available broker candle for every symbol and enforces the
fixed `StartTime`; it cannot be moved forward to force the preflight to pass.

## Phase 5.8B: collect research-ready history

The universe is fixed in code at 27 XM Ultra Low instruments:

- 12 FX pairs;
- 5 spot metal/energy instruments;
- 10 cash equity indices.

Changing a symbol or class creates a different experiment. Expiring futures,
stocks, crypto, and thematic indices remain excluded.

First rerun the updated `InstrumentCatalog.mq5` with
`ResearchUniverseOnly=true`. This captures the new minimum-volume and margin
fields for exactly the frozen universe. Wait for:

```text
Research instrument specifications finished. Uploaded symbols: 27
```

Then copy and compile `mt5/ResearchHistoryBackfill.mq5`. Keep its default
research inputs:

- `StartTime`: `2020.01.01 00:00`;
- `EndTime`: `0` (latest available server history);
- `IncludeM15`, `IncludeH1`, `IncludeD1`: `true`;
- `BatchSize`: `200`;
- `RequestDelayMs`: `50`.

The script uses bounded date chunks, excludes forming candles, and is safe to
rerun. It imports broker bar spreads alongside price history. A zero spread is
treated as missing evidence rather than as free execution.

When the importer finishes, run the fixed preflight for the $60 validation
account:

```bash
curl -s \
  'http://127.0.0.1:3001/market-data/research-universe/preflight?accountBalance=60' \
  > /tmp/research-preflight.json

python3 - <<'PY'
import json

with open('/tmp/research-preflight.json') as file:
    report = json.load(file)

print('phase:', report['phase'])
print('universe:', report['universeSize'], report['classCounts'])
print('requirements:', report['requirements'])
print('summary:', report['summary'])

for item in report['instruments']:
    if not item['dataReady'] or not item['execution']['executableAtMinimumVolume']:
        print('symbol:', item['symbol'])
        print('  class:', item['assetClass'])
        print('  catalog ready:', item['catalogReady'])
        print('  account:', item['accountCurrency'], item['accountLeverage'])
        print('  execution:', item['execution'])
        print('  history:', item['history'])
PY
```

`researchReady` requires all 27 symbols to pass fixed price and 95% spread
coverage gates. `liveValidationReady` is stricter: all 27 must also fit the
$60 account at minimum volume under the preregistered margin and sizing
granularity limits. Phase 5.8B does not place orders and does not yet run a
strategy backtest.

Spread coverage counts distinct existing candle buckets with at least one
positive, finite spread record of any ingestion kind. It includes reconstructed bar spreads;
it is not a test of actual entry-time quotes. Neither preflight readiness flag
proves that a particular strategy's historical cost or tick-level execution
is valid. The historical-spread backtest retains its separate strict gate.

## Phase 5.8A: discover the exact XM universe

Copy `mt5/InstrumentCatalog.mq5` to `MQL5/Scripts`, compile it, and run one
instance with the existing backend URL and bridge key. Keep
`IncludeUnselectedSymbols=true`. It uploads metadata only and never places an
order.

After it prints `Instrument catalog finished`, inspect the candidates:

```bash
curl -s http://127.0.0.1:3001/market-data/instruments \
  | python3 -m json.tool
```

The `candidateAssetClass` field is intentionally only a first-pass label based
on the broker path and description. The final universe must be frozen before
any portfolio result is inspected.

`HistoricalBackfill.mq5` now also exposes `IncludeD1`. Do not start a bulk D1
backfill until the eligible universe has been selected from the catalog.

## Architecture

```text
XM MT5 demo -> live EA ---------> NestJS API -> PostgreSQL
            -> backfill script -^
```

PostgreSQL is the source of truth. A unique constraint on source, server,
symbol, timeframe, and candle open time makes live ingestion and historical
backfill idempotent across reruns and restarts.

## 1. Configure the application

Install dependencies:

```bash
cd ~/Desktop/trading-analyzer
pnpm install
```

For a fresh installation:

```bash
cp .env.example .env
```

If `.env` already exists, keep the existing `BRIDGE_API_KEY`. It also needs:

```dotenv
DATABASE_URL=postgresql://trading_analyzer:local_dev_password@127.0.0.1:5433/trading_analyzer
POSTGRES_DB=trading_analyzer
POSTGRES_USER=trading_analyzer
POSTGRES_PASSWORD=local_dev_password
POSTGRES_PORT=5433
```

Leave `TRADING_ECONOMICS_API_KEY` empty. The paid calendar provider is outside
the active research scope.

The password is only for this local development container. Use managed secrets
and a strong password before any deployment.

## 2. Start PostgreSQL and NestJS

Make sure Docker Desktop is running, then:

```bash
pnpm db:up
pnpm start:dev
```

NestJS loads `.env` and runs pending database migrations automatically.

Verify both the API and database:

```bash
curl -s http://127.0.0.1:3001/market-data/health | python3 -m json.tool
```

Expected fields include:

```json
{
  "status": "ok",
  "database": "connected"
}
```

## 3. Keep the live MT5 bridge running

The existing `MultiSymbolBridge` EA settings remain:

- `BackendUrl`: `http://127.0.0.1:3001/market-data/snapshots`
- `BridgeApiKey`: the exact value in `.env`
- `SymbolsCsv`: exact XM symbols, currently `EURUSD,USDJPY,AUDUSD`
- `AnalysisTimeframe`: `PERIOD_H1`
- `TimerSeconds`: `10`

The EA checks every 10 seconds but sends only when it sees a newly closed H1
candle. The database safely ignores a repeated candle.

## 4. Install and run historical backfill

The history importer is a script, not another continuously running EA.

1. In MT5 choose **File -> Open Data Folder**.
2. Open `MQL5/Scripts`.
3. Copy `mt5/HistoricalBackfill.mq5` into that folder.
4. Open the copied file in MetaEditor and press **Compile**.
5. Return to MT5 and refresh **Navigator -> Scripts**.
6. Drag `HistoricalBackfill` onto any chart.

Use these initial Inputs:

- `BackendUrl`: `http://127.0.0.1:3001/market-data/backfill`
- `BridgeApiKey`: the exact value in `.env`
- `SymbolsCsv`: `EURUSD,USDJPY,AUDUSD`
- `BarsPerTimeframe`: `2000`
- `BatchSize`: `100`
- `RequestDelayMs`: `100`
- `IncludeM15`, `IncludeH1`, `IncludeH4`: `true`

The base URL `http://127.0.0.1:3001` must remain in the MT5 WebRequest allow
list. The script excludes the currently forming candle, sends oldest-to-newest
chunks, and finishes automatically. Running it again is safe.

## 5. Verify coverage

Coverage per symbol and timeframe:

```bash
curl -s http://127.0.0.1:3001/market-data/coverage | python3 -m json.tool
```

Expected baseline: approximately 2,000 candles for each of the nine
symbol/timeframe combinations. A broker may return fewer bars when local or
server history is limited.

Stored EURUSD H1 history, newest first:

```bash
curl -s 'http://127.0.0.1:3001/market-data/candles?symbol=EURUSD&timeframe=PERIOD_H1&limit=20' | python3 -m json.tool
```

Direct database counts:

```bash
docker compose exec postgres psql -U trading_analyzer -d trading_analyzer -c 'SELECT symbol, timeframe, count(*) FROM market_candles GROUP BY symbol, timeframe ORDER BY symbol, timeframe;'
```

Historical rows have `null` bid, ask, spread, and tick-time observation fields
because those values were not recorded at the historical candle close. Their
OHLC and tick-volume fields are populated normally.

## 6. Run the dataset-quality gate

```bash
curl -s 'http://127.0.0.1:3001/market-data/quality?targetCandles=2000' | python3 -m json.tool
```

The report includes, for every symbol and timeframe:

- coverage against the 2,000-candle target;
- session-aware missing-candle counts and up to 20 gap locations;
- invalid OHLC and negative-volume counts;
- continuity, validity, and coverage percentages;
- a weighted score and `excellent`, `acceptable`, or `investigate` status.

The session model is empirical: a timestamp slot must recur across enough
weeks before the engine considers it part of the broker's expected session.
This accommodates broker-specific weekend boundaries and H4 bar alignment.
It then compares identical gaps across symbols on the same timeframe. Shared
gaps are reported as calendar/broker-wide and separated from actionable,
series-specific data loss. Shared gaps are never filled with synthetic candles.

When symbols contain different amounts of history, quality comparison uses the
latest aligned target-sized window for every symbol on a timeframe. Older data
is retained and reported as `availableCandles`, but it does not distort the
cross-symbol quality gate.

Pair-specific Friday-to-Sunday/Monday reopen delays are classified as
`weekend-session-gap`, not missing data. The top-level quality gate is strict:
any series-specific missing candle or invalid OHLC forces `investigate` even
when the rounded weighted score would otherwise display as 100.

Run the deterministic quality tests with:

```bash
pnpm test:quality
```

## 7. Run the fixed baseline backtest

The unoptimized baseline uses:

- H4 EMA50/EMA200 trend regime;
- H1 EMA20/EMA50 direction confirmation;
- M15 EMA20 pullback, candle direction, and RSI filter;
- signal calculation after an M15 candle closes;
- entry at the next M15 open;
- 1.5 ATR stop, 2R target, and 48-bar maximum hold;
- conservative stop-first handling when both stop and target occur in one bar;
- 2 basis points of configurable round-trip execution cost;
- 70/30 chronological in-sample/out-of-sample reporting.

Run it without changing parameters first:

```bash
curl -s -X POST http://127.0.0.1:3001/backtests/trend-pullback \
  -H 'Content-Type: application/json' \
  -d '{}' > /tmp/trend-pullback-backtest.json
```

Print the decision-relevant summary:

```bash
python3 - <<'PY'
import json

with open('/tmp/trend-pullback-backtest.json') as file:
    report = json.load(file)

print('strategy:', report['strategy'])
print('pooled:', report['pooledTradeStatistics'])
for item in report['symbols']:
    print(item['symbol'], item['conclusion'], 'IS=', item['inSample'], 'OOS=', item['outOfSample'])
PY
```

Interpretation rules:

- `insufficient-out-of-sample-trades`: no conclusion is permitted;
- `baseline-failed`: the fixed hypothesis failed after costs;
- `promising-not-validated`: eligible for further walk-forward and cost
  sensitivity testing, never immediate live trading.
- `unstable-regime-dependent`: earlier and later periods disagree, so the
  apparent recent edge is rejected until proven across additional regimes.

Each symbol also returns five chronological fold summaries. A strategy needs
positive results across at least three of five folds before it can receive the
`promising-not-validated` label.

## 8. Collect and calibrate actual spreads

Attach a second `MultiSymbolBridge` EA instance to another chart with:

- `SymbolsCsv`: `EURUSD,GBPUSD,USDJPY,AUDUSD,USDCHF,USDCAD`
- `AnalysisTimeframe`: `PERIOD_M15`
- the same backend URL and bridge key;
- `TimerSeconds`: `10`.

Keep the existing H1 instance running. After at least 100 new M15 observations
per symbol, inspect midpoint-relative spread costs:

```bash
curl -s 'http://127.0.0.1:3001/analysis/spreads?timeframe=PERIOD_M15&minimumSamples=100' | python3 -m json.tool
```

Median, 75th-percentile, and 95th-percentile spread basis points are reported.
The legacy combined fields mix provenance and may include multiple observations
for one bucket. Use `byIngestionKind` for separate live, historical-tick,
reconstructed historical-bar, and other summaries. `collecting` only describes
sample count; it does not establish entry-time coverage.

The spread report reads from a dedicated `spread_observations` table. On the
first Phase 5.2 application start, the database migration copies existing live
bid/ask observations into that table. New live snapshot batches continue to
populate it automatically. A later migration permits distinct ingestion kinds
to coexist for the same source, server, symbol, timeframe, and bucket; existing
rows are preserved. This application runs pending migrations at API startup,
so validate the migration against a separate disposable database before using
it on an existing database. A rollback is rejected if different kinds already
share a bucket; it does not delete observations to make rollback possible.

## 9. Backfill historical XM tick spreads

The historical spread importer is a separate MT5 script. It requests broker
tick history in small time chunks, keeps the first valid bid/ask tick in each
M15 bucket, and uploads only those compact observations. It does not upload
every raw tick and does not place orders.

1. In MT5 choose **File -> Open Data Folder**.
2. Open `MQL5/Scripts`.
3. Copy `mt5/HistoricalSpreadBackfill.mq5` into that folder.
4. Open the copied file in MetaEditor and press **Compile**.
5. Return to MT5 and refresh **Navigator -> Scripts**.
6. Drag `HistoricalSpreadBackfill` onto any chart.

Recommended first run:

- `BackendUrl`: `http://127.0.0.1:3001/market-data/spread-backfill`
- `BridgeApiKey`: the exact value in `.env`
- `SymbolsCsv`: `EURUSD,GBPUSD,USDJPY,AUDUSD,USDCHF,USDCAD`
- `DaysBack`: `30`
- `ChunkHours`: `6`
- `BatchSize`: `200`
- `RequestDelayMs`: `100`

The first `CopyTicksRange` request may pause while MT5 synchronizes its local
tick database with the XM server. A small requested interval can trigger a
much larger synchronization from its earliest requested time to the present.
Available history is controlled by the broker. The script logs completed and
failed symbols and then exits. Rerunning
it is safe because the database has one unique observation per source, server,
symbol, timeframe, M15 bucket, and ingestion kind. A stored historical-bar
record no longer prevents a later historical-tick record for that bucket.
The compact importer does not preserve all intrabar ticks, and a sample at the
start of a requested interval is not proof that earlier ticks did not exist.

Verify historical and live provenance separately:

```bash
docker compose exec postgres psql \
  -U trading_analyzer \
  -d trading_analyzer \
  -c "SELECT symbol, ingestion_kind, count(*) FROM spread_observations GROUP BY symbol, ingestion_kind ORDER BY symbol, ingestion_kind;"
```

Then inspect the combined calibration:

```bash
curl -s 'http://127.0.0.1:3001/analysis/spreads?timeframe=PERIOD_M15&minimumSamples=1000' | python3 -m json.tool
```

Each symbol includes `samplesByIngestionKind` so a report cannot hide whether
its evidence came from live collection or historical ticks.

Run all deterministic tests with:

```bash
pnpm test
```

## 10. Run the Phase 5.3 dynamic-cost diagnostic

This run keeps every Strategy V1 entry and exit rule frozen. Historical spread
costs now require a `historical-tick` observation at exactly the nominal M15
entry millisecond. Matching the bucket alone is insufficient. A missing or
later observation causes an HTTP 400 error instead of using a full-window
percentile. Most sampled ticks arrive after their bucket opens, so an error is
expected unless exact timestamp evidence exists for every simulated entry.

This conservative timing gate is not a tick-accurate execution simulator. It
does not prove that the candle-open price matches the quote, that intrabar
stop/target order is known, or that spread, slippage and other costs are fully
modeled. A realistic next-tick entry requires explicit tick-time price and exit
modeling. The fixed-cost mode remains a research assumption, not observed cost.

```bash
curl -sS -X POST http://127.0.0.1:3001/backtests/trend-pullback \
  -H 'Content-Type: application/json' \
  -d '{"costModel":"historical-spread","minimumSpreadMatchPercent":95}' \
  > /tmp/trend-pullback-dynamic-cost.json
```

Print the coverage gate and gross-versus-net diagnostics:

```bash
python3 - <<'PY'
import json

with open('/tmp/trend-pullback-dynamic-cost.json') as file:
    report = json.load(file)

print('strategy:', report['strategy'])
print('pooled coverage:', report['pooledCostCoverage'])
for item in report['symbols']:
    all_trades = item['all']
    print(
        item['symbol'],
        'conclusion=', item['conclusion'],
        'match=', item['costCoverage']['matchPercent'],
        'fallback=', item['costCoverage']['fallback'],
        'grossR=', all_trades['averageGrossR'],
        'costR=', all_trades['averageCostR'],
        'netR=', all_trades['averageNetR'],
    )
PY
```

For each trade, Phase 5.3 records:

- the spread basis points of a historical tick observed at the nominal entry
  millisecond;
- spread cost converted into the trade's stop-risk unit (`costR`);
- gross R before costs and net R after costs;
- long/short direction, raw broker-timestamp hour, ATR percentage, RSI, and H1
  and H4 EMA separation.

The response aggregates those fields by direction, hour, winners versus
losers, and market context. The historical-spread mode no longer substitutes
the selected window's P75 spread: that calculation could include observations
made after an earlier trade. Missing exact evidence fails the request closed.
Existing reports created under the previous matching and fallback rules should
not be treated as validated execution-cost estimates.

Do not tune Strategy V1 from these slices. Their purpose is to explain where
the rejected baseline loses money and to define a distinct Strategy V2
hypothesis before any new backtest is run.

## 11. Falsify Strategy V2A confirmation

V2A keeps the V1 trend, pullback, stop, target, and maximum holding rules. Its
single market hypothesis is that a pullback needs renewed continuation before
entry. A long setup must break the pullback candle's high, and a short setup
must break its low, within the next four closed M15 candles. Entry occurs at
the following M15 open. An unconfirmed setup expires.

The endpoint requires historical spread costs and rejects an otherwise valid
entry when its exact spread exceeds `0.25R` of the planned stop distance. The
four-bar window and `0.25R` gate are frozen constants, not request parameters.

```bash
curl -sS -X POST \
  http://127.0.0.1:3001/backtests/trend-pullback-confirmation \
  -H 'Content-Type: application/json' \
  -d '{"minimumSpreadMatchPercent":95}' \
  > /tmp/backtest-v2a.json
```

Print the decision summary:

```bash
python3 - <<'PY'
import json

with open('/tmp/backtest-v2a.json') as file:
    report = json.load(file)

print('strategy:', report['strategy'])
print('pooled coverage:', report['pooledCostCoverage'])
print('pooled trades:', report['pooledTradeStatistics'])

for item in report['symbols']:
    print(
        item['symbol'],
        'conclusion=', item['conclusion'],
        'setups=', item['setupDiagnostics'],
        'folds=', f"{item['profitableFolds']}/5",
        'all=', item['all'],
        'OOS=', item['outOfSample'],
    )
PY
```

`setupDiagnostics` separates all detected pullbacks into confirmed, expired,
cost-rejected, and entered groups. This prevents a strategy with only a few
surviving trades from looking convincing. V2A is rejected when its OOS sample
is insufficient, OOS expectancy is non-positive, or fewer than three of five
chronological folds are profitable after exact costs.

Economic events are intentionally not included in V2A. They will be tested as
a separately attributable risk filter only after the confirmation hypothesis
has been measured.

## 12. Dormant: MT5 economic calendar

Economic-calendar research is no longer active because reliable historical
coverage requires a paid provider and is not necessary to falsify the current
price-only hypotheses. Do not run this importer. The code and schema remain
for auditability only; no strategy joins candles to these records.

Phase 5.5 stores event definitions separately from timestamped releases. This
preserves MetaQuotes event/value IDs, currencies, importance, release values,
revisions, and raw XM trade-server timestamps. Re-running the import updates
the same identities instead of creating duplicate rows.

After installing this project version, restart NestJS once. The new database
migration runs automatically and creates:

- `economic_event_definitions`;
- `economic_event_releases`;
- `economic_event_coverage_gaps`.

Install the importer:

1. In MT5 choose **File -> Open Data Folder**.
2. Open `MQL5/Scripts`.
3. Copy `mt5/HistoricalEconomicCalendarBackfill.mq5` into that folder.
4. Open the copied file in MetaEditor and press **Compile**.
5. Return to MT5 and refresh **Navigator -> Scripts**.
6. Drag `HistoricalEconomicCalendarBackfill` onto any chart.

Recommended first run:

- `BackendUrl`: `http://127.0.0.1:3001/market-data/economic-events/backfill`
- `CoverageUrl`: `http://127.0.0.1:3001/market-data/economic-events/coverage`
- `BridgeApiKey`: the exact value in `.env`
- `CurrenciesCsv`: `USD,EUR,GBP,JPY,AUD,CHF,CAD`
- `DaysBack`: `180`
- `ChunkDays`: `7`
- `BatchSize`: `50`
- `RequestDelayMs`: `100`

The API URL uses the same already-approved `http://127.0.0.1:3001` WebRequest
base. This is a one-time script, not another continuously attached EA. It
queries calendar history in small ranges, resolves event and country metadata,
uploads batches, reports unresolved definitions, and exits. If MetaTrader
returns calendar timeout `5401`, version `1.004` automatically shrinks that
request window down to one day. If the aggregate one-day query still times
out, it uses MetaQuotes' per-event history API. A timed-out event is recorded
with its exact event ID while the remaining events from that day are imported.
Only a failure of the fallback itself creates a full-day gap. A later successful
rerun resolves recovered event-specific or full-day gaps.

If an earlier run stopped partway through, rerun only its failed currencies.
For example, use `USD,EUR,GBP,JPY,AUD` in `CurrenciesCsv`. The database upserts
MetaQuotes identities, so repeating already accepted releases is safe.

Check database coverage and integrity:

```bash
curl -s \
  'http://127.0.0.1:3001/market-data/economic-events/quality?minimumReleases=100&maximumStalenessDays=14' \
  | python3 -m json.tool
```

`ready` requires at least the requested number of releases for all seven
currencies, a newest release no more than the configured number of days old,
and zero orphan releases, incomplete definitions, unsupported currency
records, or open coverage gaps. `collecting` means coverage is incomplete. A
currency becomes `stale` when an import stopped too far in the past and `gap`
when at least one recorded interval or event could not be retrieved. Both conditions
make the overall status `investigate`; integrity failures do the same.

Inspect recent high-importance USD releases:

```bash
curl -s \
  'http://127.0.0.1:3001/market-data/economic-events?currency=USD&importance=3&limit=20' \
  | python3 -m json.tool
```

Direct database counts:

```bash
docker compose exec postgres psql \
  -U trading_analyzer \
  -d trading_analyzer \
  -c "SELECT currency, count(*) FROM economic_event_releases GROUP BY currency ORDER BY currency;"
```

Inspect open intervals and event IDs that future event backtests must exclude:

```bash
docker compose exec postgres psql \
  -U trading_analyzer \
  -d trading_analyzer \
  -c "SELECT currency, range_from, range_to, NULLIF(event_id, '') AS event_id, error_code FROM economic_event_coverage_gaps WHERE status = 'open' ORDER BY currency, range_from, event_id;"
```

Phase 5.5 does not use actual, forecast, or surprise values in a backtest.
Historical backfill gives the current calendar history snapshot, not proof of
what a trader knew at every original publication instant. The first permitted
event experiment will therefore use only currency, scheduled time, event
identity, and importance.

## 13. Dormant: Trading Economics replacement source

Do not purchase or configure Trading Economics for this project. This adapter
is retained but is outside the active research scope.

Do not continue retrying the MT5 historical calendar importer when it produces
systematic `5401` timeouts. Phase 5.6 can retrieve a separate calendar source
through NestJS. Its records use:

- `source=trading-economics-calendar`;
- `server=utc`;
- calendar-only values (`actual`, `previous`, and `forecast` remain null).

First validate one currency over one weekday-heavy week. This small call avoids
consuming a trial allowance on an unverified full import:

```bash
curl -sS -X POST \
  'http://127.0.0.1:3001/market-data/economic-events/providers/trading-economics/backfill' \
  -H "x-bridge-key: $BRIDGE_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{
    "from":"2026-07-13",
    "to":"2026-07-17",
    "currencies":["USD"],
    "minimumImportance":1
  }' | python3 -m json.tool
```

Inspect only the replacement source:

```bash
curl -s \
  'http://127.0.0.1:3001/market-data/economic-events?source=trading-economics-calendar&currency=USD&importance=3&limit=20' \
  | python3 -m json.tool
```

Run its source-specific quality report so old MT5 coverage gaps do not pollute
the result:

```bash
curl -s \
  'http://127.0.0.1:3001/market-data/economic-events/quality?source=trading-economics-calendar&minimumReleases=20&maximumStalenessDays=14' \
  | python3 -m json.tool
```

Trading Economics timestamps are stored as UTC. Existing XM candle timestamps
remain raw broker-server seconds, so Phase 5.6 deliberately does not perform an
event/candle join.

## 14. Falsify the preregistered GOLD# session breakout

Phase 5.7 tests one genuinely distinct, gold-only hypothesis. It does not reuse
the rejected trend-pullback signals and does not use an economic calendar.
Strategy constants are frozen in code and cannot be changed through the API:

- instrument: `GOLD#` only;
- reference range: raw XM broker hours `01:00` through `07:45`;
- eligible signal window: broker hours `08:00` through `16:45`;
- signal: the first M15 candle that closes strictly outside the completed
  reference range;
- entry: the following M15 open;
- stop distance: distance back to the broken range boundary, with a `0.75 ATR`
  minimum;
- target: `1.5R`;
- timeout: `20` M15 bars;
- at most one trade per broker day;
- conservative stop-first treatment of same-bar stop/target collisions;
- historical spread cost requires a historical tick at the nominal entry
  millisecond; missing evidence fails closed with no full-window fallback.

The reference range must contain all 28 consecutive M15 bars. Incomplete days
are skipped rather than repaired or synthesized. “Broker hour” is a label for
the raw XM timestamp convention; it is not claimed to be UTC.

Run the preregistered test once without changing its rules:

```bash
curl -sS -X POST \
  'http://127.0.0.1:3001/backtests/gold-session-breakout' \
  -H 'Content-Type: application/json' \
  -d '{
    "maxM15Bars":10000,
    "minimumSpreadMatchPercent":95
  }' > /tmp/gold-session-breakout-v1.json
```

Print the decision record:

```bash
python3 - <<'PY'
import json

with open('/tmp/gold-session-breakout-v1.json') as file:
    report = json.load(file)

print('strategy:', report['strategy'])
print('rules:', report['config']['rules'])
print('acceptance criteria:', report['acceptanceCriteria'])
print('cost coverage:', report['pooledCostCoverage'])
print('all trades:', report['pooledTradeStatistics'])

for item in report['symbols']:
    print('symbol:', item['symbol'])
    print('conclusion:', item['conclusion'])
    print('sessions:', item['sessionDiagnostics'])
    print('acceptance:', item['acceptance'])
    print('in sample:', item['inSample'])
    print('out of sample:', item['outOfSample'])
    print('profitable folds:', item['profitableFolds'], '/ 5')
PY
```

The screen can receive `promising-not-validated` only when all preregistered
checks pass: at least 20 OOS trades, at least `0.05R` average OOS net
expectancy, OOS profit factor at least `1.10`, at least three of five profitable
chronological folds, OOS drawdown no more than `10%`, at least five OOS trades
in each direction, and positive in-sample expectancy. Passing is permission for
further validation only—not for live signals. Any failed result is recorded
without changing the session, stop, target, or time-window constants.

## Database lifecycle

Stop the database without deleting its data:

```bash
pnpm db:down
```

Start it again:

```bash
pnpm db:up
```

The named Docker volume preserves the records. Do not add `-v` unless you
deliberately intend to delete all stored candles.

## Current limitations

- The empirical session model requires multiple weeks of data; it is not meant
  for a newly listed instrument with only a few days of history.
- Quality analysis currently loads the selected dataset into application
  memory. This is acceptable at the current 200,000-row scale but will move to
  background jobs and precomputed summaries as the universe grows.
- MT5 timestamps remain raw integer seconds from the broker feed. Calendar
  labels remain provisional until broker timezone metadata is stored.
- OHLC bars do not reveal intrabar price order. Ambiguous stop/target bars are
  deliberately resolved against the strategy.
- Pooled trade statistics are not a portfolio simulation and do not model
  simultaneous exposure or cross-pair correlation.
- Dynamic execution costs are reconstructed from the first valid bid/ask tick
  in each M15 bucket, not from every possible fill inside that bucket.
- Broker tick-history depth is not guaranteed. A successful API response does
  not prove that every requested historical interval was available.
- Historical calendar actual/forecast fields are not yet point-in-time
  snapshots. They must not be used as pre-release model features.
- Economic events are stored and auditable but are not connected to either
  rejected strategy.
- Economic-calendar collection and paid-provider research are dormant.
- External UTC events cannot be joined to raw XM server timestamps until a
  broker-offset history has been calibrated and verified.
- No approved live signals, notifications, position sizing, or orders exist.
