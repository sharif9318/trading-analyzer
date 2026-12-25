"""One completed M15 retest, then a fully repriced entry. See entry_retest.md."""
import argparse
import json
from pathlib import Path
import tempfile

import feature_screen as screen
from feature_screen import np, pd, s, require, targets


def window(rows, bars, offsets):
    """Check only the bars requested. Offsets are relative to the given opening time."""
    ids = rows.i.to_numpy()[:, None] + offsets
    require(ids.size and ids.min() >= 0 and ids.max() < len(bars), 'Missing M15 history')
    times = pd.to_datetime(rows.entry, unit='s').to_numpy()[:, None]
    require(np.array_equal(bars.time.to_numpy()[ids], times + offsets*np.timedelta64(15, 'm')),
            'Incomplete or shifted M15 grid')
    o, high, low, close = [bars[k].to_numpy()[ids] for k in ('open', 'high', 'low', 'close')]
    require(np.isfinite([o, high, low, close]).all() and (low > 0).all()
            and (low <= np.minimum(o, close)).all() and (high >= np.maximum(o, close)).all(),
            'Invalid bid candles')
    return ids, high, low, close


def decide(signals, bars):
    """The final required bar opens at the old entry, one bar before the new entry."""
    rows = signals[['entry', 'i', 'sign', 'boundary', 'atr14']].copy()
    require(rows.entry.is_monotonic_increasing and rows.entry.is_unique
            and rows.sign.isin([-1, 1]).all() and rows.entry.mod(900).eq(0).all()
            and np.isfinite(rows[['boundary', 'atr14']]).all().all()
            and (rows[['boundary', 'atr14']] > 0).all().all(), 'Invalid signal')
    _, high, low, close = window(rows, bars, np.array([-1, 0]))
    side, boundary = rows.sign.to_numpy(), rows.boundary.to_numpy()
    require((side*(close[:, 0]-boundary) > 0).all(), 'Signal did not break the boundary')
    outside = side*(close[:, 1]-boundary) > 0
    touched = np.where(side > 0, low[:, 1] <= boundary, high[:, 1] >= boundary)
    tr = np.maximum(high[:, 1], close[:, 0]) - np.minimum(low[:, 1], close[:, 0])
    rows['signal_entry'] = rows.entry
    rows['entry'] += 900
    rows['i'] += 1
    rows['atr14'] += (tr-rows.atr14)/14
    rows['retest'] = outside & touched
    rows['outside_no_touch'] = outside & ~touched
    rows['failed_close'] = ~outside
    return rows


def price(entries, bars):
    """Replay the next 20 bars from scratch for selected and skipped candidates."""
    ids, *_ = window(entries, bars, np.arange(20))
    spreads = bars.spread.to_numpy()[ids]
    require(np.isfinite(spreads).all() and (spreads >= 0).all(), 'Invalid spread')
    quarter = pd.to_datetime(entries.entry, unit='s').dt.to_period('Q')
    end = pd.to_datetime(entries.entry + 20*900, unit='s').dt.to_period('Q')
    require(quarter.equals(end), 'Replay reaches next quarter')
    paths = targets.replay_bars(entries, bars)
    require(np.isfinite(paths['risk']).all() and (paths['risk'] > 0).all(), 'Invalid risk')
    return pd.DataFrame(dict(
        outcome=paths['outcome'][:, targets.BASE], r_low=paths['low'][:, targets.BASE],
        r_high=paths['high'][:, targets.BASE], risk_pips=paths['risk']*10000,
        exit_bar=paths['bar'][:, targets.BASE]), index=entries.index)


def payoff(net):
    equity = np.r_[0., np.cumsum(net)]
    return dict(net_R=float(equity[-1]), max_dd_R=float((np.maximum.accumulate(equity)-equity).max()))


def card(frame, name):
    selected = frame[name].to_numpy()
    summary = s.counts(frame.outcome.to_numpy(), selected)
    risk = frame.risk_pips.to_numpy()[selected]
    for bound in ('low', 'high'):
        r = frame['r_'+bound].to_numpy()[selected]
        summary[bound] = dict(extra_005R=payoff(r-.05), extra_half_pip=payoff(r-.5/risk),
                              no_extra=payoff(r))
    return summary


def control_sensitivity(immediate, delayed):
    """Descriptive check after the screen. Hold decisions fixed when dropping a quarter."""
    keep = delayed.agreement
    hit_then = immediate.outcome.eq('target')
    hit_later = delayed.outcome.eq('target')
    rows = delayed.loc[keep]
    pnl = rows.r_low-.05
    totals = pnl.groupby(rows.quarter).sum().reindex(delayed.quarter.unique(), fill_value=0.)
    subset = pnl.sum()-totals
    return dict(targets_retained=int((keep & hit_then & hit_later).sum()),
                targets_lost=int((keep & hit_then & ~hit_later).sum()),
                targets_gained=int((keep & ~hit_then & hit_later).sum()),
                timeout_marks_before_extra_R=float(rows.loc[rows.outcome.eq('timeout'), 'r_low'].sum()),
                quarters=len(totals), positive_quarters=int((totals > 0).sum()),
                leave_one_quarter_out_low_R=[float(subset.min()), float(subset.max())],
                positive_subsets=int((subset > 0).sum()))


def summarize(immediate, delayed):
    require(immediate.entry.equals(delayed.signal_entry)
            and (delayed.entry == immediate.entry + 900).all()
            and immediate.agreement.equals(delayed.agreement), 'Misaligned comparison')
    for frame in (immediate, delayed):
        require(frame.outcome.isin(['target', 'stop', 'timeout', 'ambiguous']).all()
                and frame.outcome.eq('target').any() and frame.agreement.any()
                and np.isfinite(frame[['r_low', 'r_high', 'risk_pips']]).all().all()
                and (frame.risk_pips > 0).all() and (frame.r_low <= frame.r_high).all(),
                'Incomplete scorecard')
    groups = ['retest', 'outside_no_touch', 'failed_close']
    require(delayed[groups].sum(axis=1).eq(1).all(), 'Missing or overlapping states')
    original = card(immediate, 'agreement')
    control = card(delayed, 'agreement')
    candidate = card(delayed, 'retest')
    lower = candidate['low']
    checks = dict(
        sample=candidate['selected'] >= 30,
        precision=candidate['selected'] > 0 and candidate['precision_low'] > control['precision_high'],
        recall=candidate['recall_low'] > control['recall_high'],
        positive_R=lower['extra_005R']['net_R'] > 0,
        positive_pips=lower['extra_half_pip']['net_R'] > 0,
        beats_immediate=lower['extra_005R']['net_R'] > original['low']['extra_005R']['net_R'])

    def pool(frame):
        return dict(clear_targets=int(frame.outcome.eq('target').sum()),
                    ambiguous=int(frame.outcome.eq('ambiguous').sum()))

    quarters = {}
    for quarter, rows in delayed.groupby('quarter'):
        result = card(rows, 'retest')
        quarters[quarter] = dict(selected=result['selected'], hits=result['targets'],
                                 ambiguous=result['ambiguous'],
                                 net_low_R=result['low']['extra_005R']['net_R'])
    return dict(candidates=len(delayed), original_pool=pool(immediate), delayed_pool=pool(delayed),
                immediate_agreement=original, delayed_agreement=control, retest=candidate,
                agreement_timing=control_sensitivity(immediate, delayed),
                other_closes={k: s.counts(delayed.outcome.to_numpy(), delayed[k].to_numpy())
                              for k in groups[1:]},
                retest_by_quarter=quarters, criteria=checks, advance=all(checks.values()))


def run():
    d, x, m = screen.development_data()
    flags = pd.concat([screen.fold(d, x, q) for q in screen.QUARTERS], verify_integrity=True)
    signals = d.loc[d.year.isin([2024, 2025])]
    require(len(signals) == 310 and flags.entry.equals(signals.entry), 'Candidate pool changed')
    control = flags[['quarter', 'rf_score', 'rf_cut', 'control_score', 'logistic_cut', 'agreement']]
    delayed = decide(signals, m).join(control)
    original = price(signals, m)
    for key in ('outcome', 'r_low', 'r_high'):
        require(original[key].equals(signals[key]), 'Immediate replay changed')
    original = original.assign(entry=signals.entry, agreement=flags.agreement)
    require(original.agreement.sum() == 44 and
            (original.agreement & original.outcome.eq('target')).sum() == 15,
            'Agreement control changed')
    delayed = delayed.join(price(delayed, m))
    report = summarize(original, delayed)
    ledger = delayed.join(original.drop(columns=['entry', 'agreement']).add_prefix('immediate_'))
    return report, ledger


def save(report, ledger):
    private = s.ROOT.parent/'private'
    require(not private.is_symlink(), 'Use a local private output directory')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='entry-retest-', dir=private))
    ledger.to_csv(folder/'decisions.csv', index=False)
    (folder/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return folder


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--save', action='store_true', help='Save all candidate decisions privately')
    args = cli.parse_args()
    summary, entries = run()
    print(json.dumps(summary, indent=2, allow_nan=False))
    if args.save:
        print('Saved', save(summary, entries).relative_to(s.ROOT.parent.parent))
