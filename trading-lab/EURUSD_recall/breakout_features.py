"""Closed-bar features for the archived EURUSD EMA candidates."""
import numpy as np
import pandas as pd


FEATURES = ['efficiency_16', 'compression_4_16', 'break_fraction', 'h4_body']


def _bars(frame, end, count, minutes):
    """Look up exactly count consecutive candles ending just before end."""
    times = pd.DatetimeIndex(frame.time)
    if not times.is_unique or not times.is_monotonic_increasing or times.tz is not None:
        raise ValueError('Expected ordered unique broker time labels')
    offsets = np.arange(-count, 0) * np.timedelta64(minutes, 'm')
    grid = end.to_numpy()[:, None] + offsets
    rows = times.get_indexer(grid.ravel())
    start = times.searchsorted(grid[:, 0])
    if (rows < 0).any() or (times.searchsorted(end) - start != count).any():
        raise ValueError(f'Incomplete or irregular {minutes}-minute candle window')

    fields = ['open', 'high', 'low', 'close', 'tick_volume']
    values = frame.iloc[rows][fields].to_numpy(dtype=float)
    o, hi, lo, c, ticks = values.T
    if (not np.isfinite(values).all() or (lo <= 0).any() or (hi <= lo).any()
            or (hi < np.maximum(o, c)).any() or (lo > np.minimum(o, c)).any()
            or (ticks <= 0).any() or (ticks != np.floor(ticks)).any()):
        raise ValueError('Invalid candle prices or tick volume')
    return tuple(x.reshape(grid.shape) for x in values.T)


def _h4_body(entry, sign, m, h):
    # Raw broker-clock blocks anchored at midnight. At 12:00 the 08:00
    # block is complete. At 11:45 the latest complete block starts at 04:00.
    end = entry.floor('4h')
    hourly = _bars(h, end, 4, 60)
    o, hi, lo, c, v = (x.reshape(len(entry), 4, 4) for x in _bars(m, end, 16, 15))
    rebuilt = (o[:, :, 0], hi.max(2), lo.min(2), c[:, :, -1], v.sum(2))
    if any(not np.array_equal(a, b) for a, b in zip(hourly, rebuilt)):
        raise ValueError('H1 and M15 candles disagree in completed H4 block')
    o, hi, lo, c, _ = hourly
    return sign * (c[:, -1] - o[:, 0]) / (hi.max(1) - lo.min(1))


def panel(d, m, h):
    """Return features indexed like d, using only entry, sign and boundary.

    Entry is in broker seconds. The final M15 candle before entry is the
    signal. Both regime measures end one candle earlier.
    """
    entry = pd.DatetimeIndex(pd.to_datetime(d.entry, unit='s'))
    sign = d.sign.to_numpy()
    boundary = d.boundary.to_numpy(dtype=float)
    if (entry.hasnans or not entry.equals(entry.floor('15min'))
            or not np.isin(sign, [-1, 1]).all()
            or not np.isfinite(boundary).all() or (boundary <= 0).any()):
        raise ValueError('Invalid candidate timing, sign or boundary')

    # One prior close, twenty pre-signal true ranges and the signal itself.
    _, hi, lo, c, _ = _bars(m, entry, 22, 15)
    previous = c[:, :-2]
    tr = np.maximum(hi[:, 1:-1], previous) - np.minimum(lo[:, 1:-1], previous)
    track = c[:, -18:-1]
    path = np.abs(np.diff(track, axis=1)).sum(1)
    if (path <= 0).any():
        raise ValueError('Zero pre-signal price path')
    distance = sign * (c[:, -1] - boundary)
    if (distance <= 0).any():
        raise ValueError('Signal must close strictly beyond the boundary')

    features = pd.DataFrame({
        'efficiency_16': np.abs(track[:, -1] - track[:, 0]) / path,
        'compression_4_16': tr[:, -4:].mean(1) / tr[:, :16].mean(1),
        'break_fraction': distance / (hi[:, -1] - lo[:, -1]),
        'h4_body': _h4_body(entry, sign, m, h),
    }, index=d.index)
    if not np.isfinite(features.to_numpy()).all():
        raise ValueError('Nonfinite breakout features')
    return features
