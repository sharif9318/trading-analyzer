"""Check a completed ExportEarlierEURUSD batch without merging or scoring it."""
import argparse
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import sys

import session_audit
from study import np, pd, ROOT


FILES = Path.home() / ('Library/Application Support/net.metaquotes.wine.metatrader5/'
                       'drive_c/Program Files/MetaTrader 5/MQL5/Files')
START = pd.Timestamp('2021-01-01')
OVERLAP = pd.Timestamp('2022-11-01')
STOP = pd.Timestamp('2022-12-01')
SERVER = 'XMGlobal-MT5 5'
HEADER = 'time,open,high,low,close,tick_volume,spread_points,point,digits,server'
MARKER = 'status,symbol,server,from_inclusive,to_exclusive,m15_rows,h1_rows'
FIELDS = ['open', 'high', 'low', 'close']

# Published XM FOREX hours (GMT+2). Use the original winter broker labels.
# https://www.xm.com/assets/newsletters/XM2020/Christmas_holidays_2020/XM/en_XM-holiday-trading-hours-2020.pdf
# https://www.xm.com/assets/pdf/new/holiday_schedule/2021/EN_XM-holiday-trading-hours-2021.pdf
# Each value is the exclusive close in minutes after midnight for that date.
FOREX_CLOSE = {
    pd.Timestamp('2021-01-01'): 0,
    pd.Timestamp('2021-12-24'): 18*60 + 50,
    pd.Timestamp('2021-12-31'): 18*60 + 50,
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_new(path, limit):
    check(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= limit,
          'Missing, unsafe or oversized export file')
    content = path.read_bytes()
    check(content.isascii() and content.endswith(b'\n') and b'\0' not in content,
          'Unexpected encoding or incomplete final line')
    return content.decode('ascii')


def read_bars(path, label, count):
    text = read_new(path, 12 * 1024**2)
    lines = text.splitlines()
    check(len(lines) == count+1 and lines[0] == HEADER
          and all(line.count(',') == 9 and '"' not in line for line in lines[1:]),
          f'{label} row count or format differs from the manifest')
    frame = pd.read_csv(StringIO(text), dtype=str, keep_default_na=False)
    check(frame.server.eq(SERVER).all() and frame.digits.eq('5').all()
          and frame.point.eq('0.00001').all(), 'Unexpected broker or point size')
    times = pd.to_datetime(frame.time, format='%Y-%m-%d %H:%M', errors='coerce')
    check(times.notna().all() and times.dt.strftime('%Y-%m-%d %H:%M').equals(frame.time)
          and times.is_monotonic_increasing and times.is_unique
          and times.between(START, STOP, inclusive='left').all()
          and times.equals(times.dt.floor('15min' if label == 'M15' else 'h')),
          f'{label} timestamps invalid or outside requested period')
    frame['time'] = times
    for k in FIELDS + ['tick_volume', 'spread_points']:
        fmt = r'[0-9]{1,5}\.[0-9]{5}' if k in FIELDS else r'[0-9]{1,12}'
        check(frame[k].str.fullmatch(fmt).all(), f'Invalid {label} {k} format')
        frame[k] = frame[k].astype(float if k in FIELDS else 'int64')
    check(frame.low.gt(0).all() and frame.tick_volume.gt(0).all()
          and frame.low.le(frame[['open', 'close']].min(axis=1)).all()
          and frame.high.ge(frame[['open', 'close']].max(axis=1)).all(),
          f'Invalid {label} price or volume')
    months = pd.period_range(START, OVERLAP, freq='M')
    check(times.dt.to_period('M').nunique() == len(months), f'Incomplete {label} month coverage')
    return frame


def check_overlap(frame, label):
    name = f'inputs/EURUSD_{label}_bars.csv'
    expected = {n: digest for digest, n in
                (line.split() for line in (ROOT/'hashes.txt').read_text().splitlines())}
    path = ROOT/name
    check(sha256(path.read_bytes()).hexdigest() == expected[name], 'Frozen bars changed')
    frozen = pd.read_csv(path, parse_dates=['time'], float_precision='round_trip')
    frozen = frozen.loc[frozen.time.between(OVERLAP, STOP, inclusive='left')]
    actual = frame.loc[frame.time >= OVERLAP]
    fields = ['time', *FIELDS, 'tick_volume', 'spread_points']
    check(len(frozen) > 0 and all(np.array_equal(frozen[k], actual[k]) for k in fields),
          f'{label} November 2022 overlap mismatch')
    return len(actual)


def compare_timeframes(m, h):
    groups = m.groupby(m.time.dt.floor('h'))
    check(groups.size().eq(4).all(), 'Incomplete M15 hour')
    rebuilt = groups.agg(dict(open='first', high='max', low='min', close='last', tick_volume='sum'))
    check(rebuilt.equals(h.set_index('time')[list(rebuilt)]), 'M15 and H1 grids or OHLCV disagree')


def missing_slots(times, start, stop):
    """Weekday range, scan and holding slots through the last delayed exit."""
    slots = pd.date_range(start, stop, inclusive='left', freq='15min')
    # Last trigger opens 16:45, delayed entry 17:15, last bar opens 22:00.
    return slots[(slots.dayofweek < 5) & (slots.hour >= 1) &
                 (slots.hour*60 + slots.minute <= 22*60) & ~slots.isin(times)]


def calendar_review(m, h, missing):
    """Explain only exact, date-specific exceptions after validating both series."""
    unresolved = set(missing.normalize())
    resolved = set()
    for day, minutes in FOREX_CLOSE.items():
        for frame, step in ((m, 15), (h, 60)):
            actual = pd.DatetimeIndex(frame.time[frame.time.dt.normalize() == day])
            # The last 18:45 M15 and 18:00 H1 bars exist but end at 18:50.
            expected = day + pd.to_timedelta(np.arange(0, minutes, step), unit='min')
            if not actual.equals(expected):
                unresolved.add(day)
                break
        else:
            resolved.add(day)
            unresolved.discard(day)

    def dates(days):
        return [str(day.date()) for day in sorted(days)]

    return dict(resolved_dates=dates(resolved), unresolved_dates=dates(unresolved))


def complete_windows(entries, times, delay=0):
    """Check 20 full M15 intervals from entry plus delay bars, in broker time."""
    entries, times = pd.DatetimeIndex(entries), pd.DatetimeIndex(times)
    check(isinstance(delay, (int, np.integer)) and not isinstance(delay, bool) and delay >= 0,
          'Expected a nonnegative M15 delay')
    for index in (entries, times):
        check(index.tz is None and not index.hasnans and index.equals(index.floor('15min')),
              'Expected finite broker times on the M15 grid')
    check(times.is_unique and times.is_monotonic_increasing, 'Invalid M15 timestamp order')
    # Shortened bars are legitimate completed inputs after the holiday.
    # They cannot stand in for a full 15-minute interval in a 5-hour replay.
    for day, minutes in FOREX_CLOSE.items():
        close = day + pd.Timedelta(minutes=minutes)
        times = times[(times + pd.Timedelta(minutes=15) <= close) |
                      (times >= day + pd.Timedelta(days=1))]
    grid = entries.to_numpy()[:, None] + (np.arange(20)+delay)*np.timedelta64(15, 'm')
    return (times.get_indexer(grid.ravel()).reshape(grid.shape) >= 0).all(axis=1)


def inspect_batch(manifest):
    match = re.fullmatch(r'(EURUSDEarlier_[0-9]+_[0-9]+_)manifest\.csv', manifest.name)
    check(match, 'Expected a dated export manifest')
    lines = read_new(manifest, 512).splitlines()
    check(len(lines) == 2 and lines[0] == MARKER, 'Expected a single manifest record')
    data = lines[1].split(',')
    check(len(data) == 7 and data[:5] == ['complete', 'EURUSD', SERVER, '2021-01-01 00:00',
          '2022-12-01 00:00'] and all(re.fullmatch('[1-9][0-9]{0,5}', v) for v in data[5:]),
          'Incomplete batch or wrong identity, time bounds or counts')
    m, h = [read_bars(manifest.with_name(match[1]+label+'.csv'), label, int(n))
            for label, n in zip(('M15', 'H1'), data[5:])]
    compare_timeframes(m, h)
    overlap = {label: check_overlap(frame, label) for frame, label in ((m, 'M15'), (h, 'H1'))}
    sessions = session_audit.audit(m, h, START, STOP)
    missing = missing_slots(m.time, START, STOP)
    calendar = calendar_review(m, h, missing)
    unresolved = bool(calendar['unresolved_dates'] or sessions['weekend_days_in_window'])
    report = dict(m15_rows=len(m), h1_rows=len(h), overlap=overlap, sessions=sessions,
                  weekdays_missing_range_or_exit_coverage=missing.normalize().nunique(),
                  calendar=calendar, status='coverage_review' if unresolved else 'structure_verified',
                  merged=False)
    return report, m, h


def validate(manifest):
    return inspect_batch(manifest)[0]


def discover(folder):
    manifests = sorted(folder.glob('EURUSDEarlier_*_manifest.csv'))
    check(manifests, 'No completed earlier-history manifest found')
    check(len(manifests) == 1, 'Multiple completed batches. Specify one manifest per check.')
    return manifests[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--mt5', action='store_true', help='Require one completed batch in MQL5/Files')
    source.add_argument('--manifest', type=Path, help='Validate one specific manifest and its siblings')
    args = parser.parse_args()
    try:
        report = validate(discover(FILES) if args.mt5 else args.manifest)
    except (OSError, UnicodeError, pd.errors.ParserError):
        sys.exit('Cannot read the expected history files')
    except ValueError as error:
        sys.exit('History check stopped. ' + str(error))
    print(json.dumps(report, indent=2))
    if report['status'] != 'structure_verified':
        sys.exit('Session coverage needs review. No history was merged.')
