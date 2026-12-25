"""Reconstruct the frozen EURUSD setup pool from completed broker bars.

The 01:00–07:45 range and 08:00–16:45 scan use the bar *open* labels
from the older eurusd_wf.py. The latest accepted trigger in the archive
opens at 16:00, so agreement cannot prove the inferred 16:45 cutoff.
Evaluate the hourly gate at the M15 close, when entry becomes possible.
No entry candle, fill, outcome or future horizon is required.
"""
import json

import study as s
from study import np, pd


START = pd.Timestamp('2023-01-01')
STOP = pd.Timestamp('2026-12-01')  # Exclusive, in broker time.
QUARTER = pd.Timedelta(minutes=15)
HOUR = pd.Timedelta(hours=1)


def _bars(frame, step, stop):
    times = pd.DatetimeIndex(frame.time)
    if times.hasnans or times.tz is not None:
        raise ValueError('Expected finite broker time labels without time zone conversion')
    use = times < stop
    bars = frame.loc[use, ['high', 'low', 'close']].copy()
    bars.index = times[use]
    t = bars.index
    if not t.is_unique or not t.is_monotonic_increasing or not t.equals(t.floor(step)):
        raise ValueError('Expected unique, ordered, grid-aligned bars')
    return bars


def _first_breaks(m, start):
    rows = []
    no_box = no_break = scan_without_box = 0
    days = m.loc[start:]
    for _, day in days.groupby(days.index.normalize()):
        slot = day.index.hour * 4 + day.index.minute // 15
        box = day[(slot >= 4) & (slot < 32)]
        if box.empty:
            # Some broker dates have only a late open, including Sundays.
            no_box += 1
            scan_without_box += int(((slot >= 32) & (slot < 68)).any())
            continue
        if len(box) != 28 or not np.isfinite(box.to_numpy()).all():
            raise ValueError('Incomplete reference range')
        high, low = box.high.max(), box.low.min()
        # Stop scanning at the first strict close outside, even if the
        # hourly gate will fail. A later gap cannot alter this decision.
        for q in range(32, 68):
            t = day.index[0].normalize() + q * QUARTER
            if t not in day.index or not np.isfinite(day.at[t, 'close']):
                raise ValueError('Missing M15 bar before the first break or scan end')
            close = day.at[t, 'close']
            if close > high or close < low:
                rows.append((t, 1 if close > high else -1, high if close > high else low))
                break
        else:
            no_break += 1
    return rows, no_box, no_break, scan_without_box


def _indicators(bars, last, step):
    # Both series must end exactly on the expected completed candle.
    # The 500 observed bars can span market closures. Also require a full
    # eight hours of uninterrupted input immediately before each decision.
    k = bars.index.get_indexer(last)
    if (k < 0).any():
        raise ValueError('Missing final completed bar')
    if (k < 499).any():
        raise ValueError('Fewer than 500 warm-up bars')
    preceding = 8 * HOUR // step - 1
    if not bars.index[k - preceding].equals(last - step * preceding):
        raise ValueError('Gap in the final eight completed hours')
    ix = k[:, None] + np.arange(-499, 1)
    hi, lo, close = (bars[col].to_numpy(dtype=float)[ix] for col in bars)
    if (not all(np.isfinite(v).all() for v in (hi, lo, close))
            or (lo <= 0).any() or (close > hi).any() or (close < lo).any()):
        raise ValueError('Invalid candle in indicator history')
    tr = hi - lo
    tr[:, 1:] = np.maximum(hi[:, 1:], close[:, :-1]) - np.minimum(lo[:, 1:], close[:, :-1])
    atr = tr[:, :14].mean(axis=1)
    for i in range(14, 500):
        atr += (tr[:, i] - atr) * (1 / 14)
    if (atr <= 0).any():
        raise ValueError('Nonpositive ATR14')
    ema = close[:, :50].mean(axis=1)
    for i in range(50, 500):
        ema += (close[:, i] - ema) * (2 / 51)
    return close[:, -1], atr, ema


def scan(m15, h1, start=START, stop=STOP):
    """Keep every first break so coverage checks can include EMA rejections."""
    m = _bars(m15, QUARTER, stop)
    h = _bars(h1, HOUR, stop)
    rows, no_box, no_break, scan_without_box = _first_breaks(m, start)
    trigger = pd.DatetimeIndex([r[0] for r in rows])
    sign = np.array([r[1] for r in rows], dtype=int)
    boundary = np.array([r[2] for r in rows], dtype=float)
    entry = trigger + QUARTER
    hourly = entry.floor('h') - HOUR
    mc, atr, _ = _indicators(m, trigger, QUARTER)
    hc, h_atr, ema = _indicators(h, hourly, HOUR)
    signals = pd.DataFrame({
        'entry': entry.as_unit('s').asi8,
        'last_input_m15': trigger, 'last_input_h1': hourly,
        'sign': sign, 'boundary': boundary, 'atr14': atr,
        'breakout': sign * (mc - boundary) / atr,
        'h1_distance': sign * (hc - ema) / h_atr,
    })
    accepted = int(signals.h1_distance.gt(0).sum())
    counts = dict(days_without_box=no_box, scan_days_without_box=scan_without_box,
                  days_without_break=no_break,
                  first_breaks=len(rows), ema_rejected=len(rows) - accepted, accepted=accepted)
    return signals, counts


def reconstruct(m15, h1, start=START, stop=STOP):
    """Audit observed broker days in [start, stop). Missing entire dates need a calendar."""
    signals, counts = scan(m15, h1, start, stop)
    return signals.loc[signals.h1_distance > 0].reset_index(drop=True), counts


def verify():
    """The shared loader verifies archive hashes. Only setup fields are compared."""
    audit, m, h = s.inputs()
    signals, counts = reconstruct(m, h)
    if len(signals) != 610 or len(signals) != len(audit):
        raise ValueError('Frozen setup count changed')
    for col in ('entry', 'sign', 'boundary', 'last_input_m15', 'last_input_h1'):
        expected = pd.to_datetime(audit[col]) if col.startswith('last_input') else audit[col]
        if not np.array_equal(signals[col], expected):
            raise ValueError(f'Archive mismatch in {col}')
    for col in ('atr14', 'breakout', 'h1_distance'):
        if not np.allclose(signals[col], audit[col], rtol=1e-12, atol=1e-15):
            raise ValueError(f'Archive mismatch in {col}')
        counts[f'{col}_exact'] = int(signals[col].eq(audit[col]).sum())
    return counts


def main():
    print(json.dumps(verify(), indent=2))


if __name__ == '__main__':
    main()
