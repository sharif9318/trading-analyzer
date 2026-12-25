"""Read-only input construction for chronology.md. No output files or model fitting."""
from hashlib import sha256

import study as s
from study import np, pd
import earlier_history as history
from earlier_history import check
from history_inventory import first_ready_day
import reconstruct_signals as signals
import targets
from verify import reference


# Content checks ignore private timestamped filenames and never change source data.
EARLIER = {
    'M15': 'f09e1f7b225d46223444f274b9bd5e96aa4d8a741f8542fda1c8bb6823c46f51',
    'H1': 'e9cb6467346ee92ec5852e6c598b0795f90e5bd6c7e2de62b858fcb0422ff81e',
    'manifest': 'a79ac022173f1250dcf174d0fe5160af74100e3c3dd6dcf278beb1ef64ea9c29',
}
COUNTS = {2021: 133, 2022: 159, 2023: 147, 2024: 157, 2025: 153, 2026: 153}
DEVELOPMENT_END = pd.Timestamp('2026-01-01')


def saved_batch():
    folders = list((s.ROOT.parent/'private').glob('earlier-history-*/raw'))
    check(len(folders) == 1, 'Specify one saved earlier-history manifest')
    return history.discover(folders[0])


def archive_calendar(m, h, entry, end=signals.STOP):
    """Match the exact archived exceptions. No blanket waiver for future years."""
    closed = ['2022-12-26', '2023-12-25', '2024-01-01', '2024-12-25', '2025-01-01',
              '2025-12-25', '2026-01-01']
    limits = {day: (0, 0) for day in closed}
    limits['2023-01-02'] = (9*60, 24*60)
    for day in ('2024-12-26', '2025-01-02', '2025-12-26', '2026-01-02'):
        limits[day] = (8*60, 24*60)
    for day in ('2024-12-24', '2024-12-31', '2025-12-24', '2025-12-31'):
        limits[day] = (0, 20*60)
    limits = {day: grid for day, grid in limits.items() if pd.Timestamp(day) < end}
    gaps = history.missing_slots(m.time, history.OVERLAP, end)
    check(set(gaps.normalize()) == set(pd.to_datetime(list(limits))), 'Unexpected archived session gap')
    for label, (start, stop) in limits.items():
        day = pd.Timestamp(label)
        for bars, step in ((m, 15), (h, 60)):
            observed = bars.time[(bars.time >= day) & (bars.time < day+pd.Timedelta(days=1))]
            # The pinned 2024 export includes one bar labelled exactly 20:00.
            # Preserve that observation for indicators. No horizon can use it.
            boundary = int(label in ('2024-12-24', '2024-12-31'))
            grid = day + pd.to_timedelta(np.arange(start, stop+boundary, step), unit='min')
            check(pd.DatetimeIndex(observed).equals(grid), 'Archived holiday grid changed')
        starts = entry[entry.normalize() == day]
        check((starts >= day + pd.Timedelta(minutes=start)).all() and
              (starts + pd.Timedelta(hours=5) <= day + pd.Timedelta(minutes=stop)).all(),
              'Entry window extends outside an archived session')
    return sorted(limits)


def join_history(manifest, end=signals.STOP):
    check(end in (DEVELOPMENT_END, signals.STOP), 'Unknown history boundary')
    report, early_m, early_h = history.inspect_batch(manifest)
    check(report['status'] == 'structure_verified', 'Earlier calendar exceptions remain unresolved')
    for key, digest in EARLIER.items():
        path = manifest.with_name(manifest.name.replace('manifest.csv', key+'.csv'))
        check(sha256(path.read_bytes()).hexdigest() == digest, 'Earlier batch differs from the locked study')
    archived, later_m, later_h = s.inputs()
    archived = archived.loc[archived.entry < end.value // 10**9].reset_index(drop=True)

    def join(early, late):
        prior = early.loc[early.time < history.OVERLAP].copy()
        prior['point'] = prior.point.astype(float)
        prior['digits'] = prior.digits.astype(int)
        prior['spread'] = prior.point*prior.spread_points
        tail = late.loc[late.time < end]
        check(tail.time.min() == history.OVERLAP, 'Unexpected archive start')
        bars = pd.concat([prior, tail], ignore_index=True)
        check(bars.time.is_unique and bars.time.is_monotonic_increasing, 'Invalid time order')
        return bars

    return archived, join(early_m, later_m), join(early_h, later_h), report['calendar']


def candidates(archived, m, h, end=signals.STOP):
    """Only closed-bar features. Preserve the frozen evaluation population."""
    start = first_ready_day(m, h)
    check(start == pd.Timestamp('2021-02-02'), 'Unexpected warm-up boundary')
    d, _ = signals.reconstruct(m, h, start, end)
    entry = pd.DatetimeIndex(pd.to_datetime(d.entry, unit='s'))
    check(entry.is_monotonic_increasing and entry.is_unique and entry.max() < end,
          'Duplicate, unordered or out-of-sample entry')
    d['year'] = entry.year
    expected = {year: n for year, n in COUNTS.items() if pd.Timestamp(year, 1, 1) < end}
    check(d.groupby('year').size().to_dict() == expected, 'Annual population changed')
    archive_dates = archive_calendar(m, h, entry, end)
    check(history.complete_windows(entry, m.time).all(), 'Missing or truncated 20-bar horizon')
    d['i'] = pd.DatetimeIndex(m.time).get_indexer(entry)
    check((d.i >= 500).all(), 'Insufficient M15 history')
    d['known_by'] = d.entry + 20*900
    old = d.year.ge(2023)
    for name in ('entry', 'sign', 'boundary', 'atr14', 'breakout', 'h1_distance'):
        check(np.array_equal(d.loc[old, name], archived[name]), 'Archived signal changed: '+name)
    for name in ('last_input_m15', 'last_input_h1'):
        check(np.array_equal(d.loc[old, name], pd.to_datetime(archived[name])), 'Wrong last input')
    d.loc[old, 'known_by'] = np.maximum(d.loc[old, 'known_by'].to_numpy(), archived.known_by.to_numpy())
    features = s.predictors(d, m, s.precompute(m))
    check(features.index.equals(d.index) and np.isfinite(features.to_numpy()).all(),
          'Missing or misaligned decision features')
    # The longer warm-up must leave the archived logistic inputs unchanged too.
    original = m.loc[m.time >= history.OVERLAP].reset_index(drop=True)
    baseline = s.predictors(archived, original, s.precompute(original))
    check(features.loc[old].reset_index(drop=True).equals(baseline),
          'Archived decision features changed')
    return d, features, archive_dates


def labels(d, m, archived):
    """Fixed spread-adjusted candle labels. Check every outcome by price arithmetic."""
    paths = targets.replay_bars(d, m)
    result = pd.DataFrame(dict(outcome=paths['outcome'][:, targets.BASE],
                               r_low=paths['low'][:, targets.BASE],
                               r_high=paths['high'][:, targets.BASE],
                               exit_bar=paths['bar'][:, targets.BASE], risk_pips=paths['risk']*1e4))
    bars = list(m[['open', 'high', 'low', 'close', 'spread']].itertuples(index=False))
    for n, row in enumerate(d.itertuples()):
        opening = bars[row.i]
        price = opening.open + (opening.spread if row.sign == 1 else 0.)
        risk = max(.75*row.atr14, row.sign*(price-row.boundary))
        label, slot, low = reference(bars[row.i:row.i+20], row.sign, price, risk, 1.5)
        high = 1.5 if label == 'ambiguous' else low
        check(result.outcome.iat[n] == label and result.exit_bar.iat[n] == slot
              and abs(result.r_low.iat[n]-low) < 1e-9 and abs(result.r_high.iat[n]-high) < 1e-9
              and abs(result.risk_pips.iat[n]-1e4*risk) < 1e-9, 'Independent replay mismatch')
    for name in ('outcome', 'exit_bar', 'r_low', 'r_high'):
        check(np.array_equal(result.loc[d.year >= 2023, name], archived[name]),
              'Frozen candle replay changed: '+name)
    return result


def load(manifest, end=signals.STOP):
    archived, m, h, calendar = join_history(manifest, end)
    d, features, archive_dates = candidates(archived, m, h, end)
    return d, features, labels(d, m, archived), dict(earlier=calendar, archive_grid_dates=archive_dates)
