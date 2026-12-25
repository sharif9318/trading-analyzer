"""Timestamp-only checks of the EURUSD reference and breakout sessions."""
from hashlib import sha256
import json

from reconstruct_signals import HOUR, QUARTER, START, STOP, pd, s


def _grid(frame, start, stop, step):
    if not pd.api.types.is_datetime64_any_dtype(frame.time):
        raise ValueError('Expected pandas broker timestamps')
    times = pd.DatetimeIndex(frame.time)
    if times.hasnans or times.tz is not None:
        raise ValueError('Expected finite, timezone-naive broker timestamps')
    times = times[(times >= start) & (times < stop)]
    if not times.is_unique or not times.is_monotonic_increasing or not times.equals(times.floor(step)):
        raise ValueError('Expected ordered unique timestamps on the broker grid')
    grid = pd.date_range(start, stop, inclusive='left', freq=step)
    return grid.isin(times).reshape(-1, pd.Timedelta(days=1) // step)


def audit(m, h, start=START, stop=STOP):
    """Count broker days over [start, stop), without inferring a trading calendar.

    Complete means both grids cover 01:00–07:45 and 08:00–16:45 M15 opens.
    Diagnostic flags overlap, including grid disagreement and partial windows.
    All incomplete weekdays remain unresolved, including possible holidays.
    """
    if (any(not isinstance(t, pd.Timestamp) or t.tz is not None or t != t.normalize()
            for t in (start, stop)) or stop <= start):
        raise ValueError('Expected increasing timezone-naive midnight bounds')
    days = pd.date_range(start, stop, inclusive='left', freq='D')
    weekday = days.dayofweek < 5
    m15 = _grid(m, start, stop, QUARTER)
    hourly = _grid(h, start, stop, HOUR).repeat(4, axis=1)
    either, both = m15 | hourly, m15 & hourly
    reference, scan = slice(4, 32), slice(32, 68)
    has_ref = either[:, reference].any(axis=1)
    has_scan = either[:, scan].any(axis=1)
    full_ref = both[:, reference].all(axis=1)
    full_scan = both[:, scan].all(axis=1)
    missing = ~either.any(axis=1)
    unresolved = weekday & ~(full_ref & full_scan)
    mismatch = (m15[:, 4:68] != hourly[:, 4:68]).any(axis=1)

    # Patterns observed in the frozen archive. Flag exact matches for review,
    # never use these patterns to waive gaps, suppress errors or select trades.
    md = days.month * 100 + days.day
    absent = missing & md.isin([101, 1225])
    late_open = md.isin([102, 1226]) & (
        (~either[:, :32].any(axis=1) & full_scan) |
        (~either[:, :36].any(axis=1) & both[:, 36:68].all(axis=1)))
    holiday_like = absent | late_open
    return dict(
        weekdays=int(weekday.sum()),
        complete_weekdays=int((weekday & full_ref & full_scan).sum()),
        unresolved_weekdays=int(unresolved.sum()),
        holiday_like_weekdays=int((unresolved & holiday_like).sum()),
        unexpected_weekdays=int((unresolved & ~holiday_like).sum()),
        missing_weekdays=int((weekday & missing).sum()),
        no_reference_with_scan=int((weekday & ~has_ref & has_scan).sum()),
        observed_without_scan=int((weekday & ~missing & ~has_scan).sum()),
        partial_reference=int((weekday & has_ref & ~full_ref).sum()),
        partial_scan=int((weekday & has_scan & ~full_scan).sum()),
        mismatched_grids=int((weekday & mismatch).sum()),
        weekend_days=int((~weekday).sum()),
        observed_weekend_days=int((~weekday & ~missing).sum()),
        weekend_days_in_window=int((~weekday & (has_ref | has_scan)).sum()),
    )


def archived():
    """Verify the two input hashes, then read only their time columns."""
    digests = {path: digest for digest, path in
               (line.split() for line in (s.ROOT/'hashes.txt').read_text().splitlines())}

    def times(frame):
        name = f'inputs/EURUSD_{frame}_bars.csv'
        path = s.ROOT/name
        if sha256(path.read_bytes()).hexdigest() != digests[name]:
            raise ValueError('Frozen broker bars changed')
        return pd.read_csv(path, usecols=['time'], parse_dates=['time'])

    return audit(times('M15'), times('H1'))


if __name__ == '__main__':
    print(json.dumps(archived(), indent=2))
