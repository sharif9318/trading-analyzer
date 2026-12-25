"""Count provisional pre-archive signals and their data dependencies. No outcome replay."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

import earlier_history as history
from earlier_history import check, np, pd, ROOT
from reconstruct_signals import scan


def first_ready_day(m, h):
    """Require 500 observations of both series by the earliest possible daily break."""
    check(len(m) >= 500 and len(h) >= 500, 'Insufficient indicator history')
    # An 08:00 trigger can use the 07:00 H1 and the 08:00 M15.
    earliest = max(m.time.iloc[499], h.time.iloc[499] + pd.Timedelta(hours=1))
    return (earliest-pd.Timedelta(hours=8)).ceil('D')


def spans_gaps(times, last, missing):
    """Flag any missing weekday slot inside the 500 observed bars of each indicator."""
    idx = pd.DatetimeIndex(times)
    end = idx.get_indexer(last)
    check((end >= 499).all(), 'Missing last input or indicator warm-up')
    return missing.searchsorted(idx[end-499]) < missing.searchsorted(idx[end], side='right')


def coverage(signals, m, h, stop):
    """Only timestamps are examined after each signal. Never bridge a gap by row number."""
    entry = pd.DatetimeIndex(pd.to_datetime(signals.entry, unit='s'))
    check(entry.is_monotonic_increasing and entry.is_unique and (entry < stop).all(),
          'Invalid entry identities')
    times = pd.DatetimeIndex(m.time[m.time < stop])
    missing = history.missing_slots(times, history.START, stop)
    bad_days = missing.normalize().unique()
    # These are potential openings, not decisions to trade. Keep all rows.
    return pd.DataFrame(dict(
        entry=signals.entry, sign=signals.sign, ema_pass=signals.h1_distance.gt(0),
        calendar_exception=entry.normalize().isin(bad_days),
        h1_gap=spans_gaps(h.time, signals.last_input_h1, missing.floor('h').unique()),
        m15_gap=spans_gaps(times, signals.last_input_m15, missing),
        immediate_complete=history.complete_windows(entry, times),
        delayed_complete=history.complete_windows(entry, times, delay=1)))


def inventory(manifest):
    report, m, h = history.inspect_batch(manifest)
    stop = history.OVERLAP
    m, h = m.loc[m.time < stop], h.loc[h.time < stop]
    start = first_ready_day(m, h)
    check(start < stop and not report['sessions']['weekend_days_in_window'],
          'Unexpected session grid or insufficient warm-up')
    signals, counts = scan(m, h, start, stop)
    flags = coverage(signals, m, h, stop)
    windows = flags.immediate_complete & flags.delayed_complete
    flags['review'] = flags.calendar_exception | flags.h1_gap | flags.m15_gap | ~windows
    # Never clear the original audit flags. Require a verified session grid
    # and both complete windows before considering a review resolved.
    flags['resolved'] = flags.review & windows & (report.get('status') == 'structure_verified')
    flags['unresolved'] = flags.review & ~flags.resolved
    if flags.unresolved.any():
        report['status'] = 'coverage_review'
    missing = history.missing_slots(m.time, history.START, stop)
    dates = pd.to_datetime(flags.entry, unit='s')
    accepted = flags.ema_pass

    def totals(selected):
        return dict(count=len(selected), on_exception_day=int(selected.calendar_exception.sum()),
                    h1_history_spans_gap=int(selected.h1_gap.sum()),
                    m15_history_spans_gap=int(selected.m15_gap.sum()),
                    immediate_complete=int(selected.immediate_complete.sum()),
                    delayed_complete=int(selected.delayed_complete.sum()),
                    flagged_once=int(selected.review.sum()),
                    resolved=int(selected.resolved.sum()), unresolved=int(selected.unresolved.sum()),
                    without_flag=int((~selected.review).sum()))

    report.update(new_rows=dict(M15=len(m), H1=len(h)), first_scan_day=str(start.date()),
                  end_exclusive=str(stop.date()), calendar_exceptions=[
                      str(day.date()) for day in missing.normalize().unique()],
                  scan=counts, first_breaks=totals(flags),
                  ema_candidates=totals(flags.loc[accepted]),
                  ema_by_year={str(y): totals(flags.loc[accepted & dates.dt.year.eq(y)])
                               for y in sorted(dates.dt.year.unique())},
                  scored=False)
    return report, flags


def snapshot(manifest):
    """Keep an exact private copy of the validated batch separate from the inventory."""
    private = ROOT.parent/'private'
    check(not private.is_symlink(), 'Expected local private directory')
    private.mkdir(mode=0o700, exist_ok=True)
    # Check the source, then revalidate the independent copy used for the inventory.
    history.validate(manifest)
    folder = Path(tempfile.mkdtemp(prefix='earlier-history-', dir=private))
    raw = folder/'raw'
    raw.mkdir(mode=0o700)
    digests = {}
    for suffix in ('M15.csv', 'H1.csv', 'manifest.csv'):
        name = manifest.name.removesuffix('manifest.csv') + suffix
        source = manifest.with_name(name)
        data = history.read_new(source, 512 if suffix == 'manifest.csv' else 12*1024**2).encode('ascii')
        (raw/name).write_bytes(data)
        digests[name] = sha256(data).hexdigest()
    report, flags = inventory(raw/manifest.name)
    for name, digest in digests.items():
        check(all(sha256((base/name).read_bytes()).hexdigest() == digest
                  for base in (raw, manifest.parent)), 'Batch changed during capture')
    (folder/'hashes.json').write_text(json.dumps(digests, indent=2)+'\n')
    flags.to_csv(folder/'coverage.csv', index=False)
    (folder/'inventory.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    return report, folder


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--mt5', action='store_true')
    source.add_argument('--manifest', type=Path)
    parser.add_argument('--save', action='store_true', help='Copy inputs and audit to a new private folder')
    args = parser.parse_args()
    try:
        path = history.discover(history.FILES) if args.mt5 else args.manifest
        if args.save:
            report, destination = snapshot(path)
            print('Private inventory saved in', destination.relative_to(ROOT.parent.parent), file=sys.stderr)
        else:
            report, _ = inventory(path)
    except (OSError, UnicodeError, pd.errors.ParserError):
        sys.exit('Unable to read or preserve the expected files')
    except ValueError as error:
        sys.exit('Inventory stopped. ' + str(error))
    print(json.dumps(report, indent=2, allow_nan=False))
