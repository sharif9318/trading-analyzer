"""Pre-entry group and cost diagnostics. See loss_diagnostic.md for the fixed plan."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tempfile

import development_quotes as quotes
import expanded_history as history
import gate_audit
from loss_report import render
import study as s
from earlier_history import check, np, pd


YEARS = (2024, 2025)
MEASURES = ('est_fraction', 'atr_pips', 'relative_atr', 'breakout', 'h1_distance')
LEVELS = {key: ('low', 'middle', 'high') for key in MEASURES}
LEVELS.update(trend=('aligned', 'opposed_or_flat'), session=('early', 'middle', 'late'),
              direction=('long', 'short'))


def features(d, m, h):
    """Use only completed M15 and H1 bars, with the original 500-bar indicator history."""
    entry = pd.DatetimeIndex(pd.to_datetime(d.entry, unit='s'))
    signal = entry - pd.Timedelta(minutes=15)
    hourly = entry.floor('h') - pd.Timedelta(hours=1)
    j = pd.DatetimeIndex(h.time).get_indexer(hourly)
    check(entry.is_monotonic_increasing and entry.is_unique and not entry.hasnans
          and (entry < history.DEVELOPMENT_END).all() and entry.equals(entry.floor('15min'))
          and signal.equals(pd.DatetimeIndex(d.last_input_m15))
          and hourly.equals(pd.DatetimeIndex(d.last_input_h1))
          and (j >= 499).all() and (d.i >= 500).all()
          and np.array_equal(pd.DatetimeIndex(m.time).get_indexer(signal), d.i-1)
          and d.sign.isin([-1, 1]).all() and ((signal.hour >= 8) & (signal.hour < 17)).all(),
          'Invalid timing, sign or warm-up')
    x = s.context(d.assign(j=j), m, h)
    out = d[['entry', 'sign']].copy()
    out['year'] = entry.year
    out['quarter'] = entry.to_period('Q').astype(str)
    out['est_fraction'] = x.est_fraction
    out['atr_pips'] = d.atr14*10000
    out['relative_atr'] = np.exp(x.slot_log_atr)
    out['breakout'] = x.breakout
    out['h1_distance'] = x.h1_distance
    out['trend'] = np.where(x.ema_slope_8h > 0, 'aligned', 'opposed_or_flat')
    out['session'] = np.select([signal.hour < 11, signal.hour < 14], ['early', 'middle'], 'late')
    out['direction'] = np.where(d.sign == 1, 'long', 'short')
    out['signal_spread_pips'] = m.spread.to_numpy()[d.i.to_numpy()-1]*10000
    values = out[list(MEASURES)].to_numpy()
    check(np.isfinite(values).all() and (values > 0).all()
          and np.isfinite(x.ema_slope_8h).all(), 'Missing or invalid pre-entry feature')
    return out


def partition(panel):
    prior = panel.loc[panel.year < YEARS[0]]
    dev = panel.loc[panel.year.isin(YEARS)].copy().reset_index(drop=True)
    check(len(prior) == 439 and len(dev) == 310 and len(panel) == 749
          and prior.entry.max() < dev.entry.min(), 'Unexpected feature population')
    cuts = {}
    for key in MEASURES:
        limits = np.quantile(prior[key], [1/3, 2/3], method='linear')
        check(np.isfinite(limits).all() and limits[0] < limits[1], 'Invalid reference distribution')
        cuts[key] = limits.tolist()
        dev[key+'_group'] = np.array(LEVELS[key])[np.searchsorted(limits, dev[key], side='left')]
    return dev, cuts


def attach(dev, checked):
    """Unknown quotes stay empty. No candle outcomes or prices enter this join."""
    check(checked and dev.entry.is_unique and dev.entry.is_monotonic_increasing, 'No checked evidence')
    data = pd.DataFrame([asdict(q) for q in checked])
    ids = pd.Index(dev.entry).get_indexer(data.entry)
    check((ids >= 0).all() and (np.diff(ids) > 0).all()
          and np.array_equal(dev.sign.iloc[ids], data.side)
          and data.outcome.isin(['target', 'stop', 'timeout']).all()
          and np.isfinite(data[['risk_pips', 'spread_points', 'gross']]).all().all()
          and (data.risk_pips > 0).all() and (data.spread_points > 0).all(),
          'Invalid or unmatched quote evidence')
    data['first_fraction'] = data.spread_points/10/data.risk_pips
    # The existing reader checks this against stop_ms == entry_ms. This
    # comparison is an execution diagnostic and never defines group membership.
    data['first_stop'] = data.first_fraction >= 1-quotes.EPS
    check(data.loc[data.first_stop, 'outcome'].eq('stop').all(), 'Inconsistent opening stop')
    return dev.merge(data.drop(columns='side'), on='entry', how='left', validate='one_to_one')


def ratio(a, b):
    return float(a/b) if b else None


def hit_bounds(group, pool_hits, pool_unknown):
    """Denominator includes the entire group, with unknowns on either side of selection."""
    n = len(group)
    hits = int(group.outcome.eq('target').sum())
    missing = int(group.outcome.isna().sum())
    return dict(n=n, checked=n-missing, targets=hits, unknown=missing,
                hit_rate=[ratio(hits, n), ratio(hits+missing, n)],
                winner_share=[ratio(hits, pool_hits+pool_unknown-missing),
                              ratio(hits+missing, pool_hits+missing)])


def economics(group):
    """Reconcile only checked observations. The upper bound is separate from their subtotal."""
    rows = group.loc[group.outcome.notna()]
    misses = len(group)-len(rows)
    stop = rows.outcome.eq('stop')
    timeout = rows.outcome.eq('timeout')
    hit = rows.outcome.eq('target')
    check((rows.loc[stop, 'gross'] <= -1+quotes.EPS).all()
          and rows.loc[hit, 'gross'].eq(1.5).all()
          and rows.loc[timeout, 'gross'].between(-1, 1.5, inclusive='neither').all(),
          'Inconsistent quote payout')
    targets = int(hit.sum())
    overshoot = float((-1-rows.loc[stop, 'gross']).sum())
    marks = float(rows.loc[timeout, 'gross'].sum())
    gross = float(rows.gross.sum())
    check(overshoot >= -1e-7 and abs(gross-(1.5*targets-int(stop.sum())-overshoot+marks)) < 1e-7,
          'Quote return decomposition mismatch')
    net = gross-.05*len(rows)
    alt = gross-float((.5/rows.risk_pips).sum())
    path = np.r_[0., np.cumsum(rows.gross.to_numpy()-.05)]
    first_stops = rows.loc[rows.first_stop.eq(True)]
    return dict(stops=int(stop.sum()), timeouts=int(timeout.sum()), target_R=1.5*targets,
                stop_overshoot_R=overshoot, timeout_R=marks, gross_R=gross,
                extra_R=.05*len(rows), net_R=net, per_checked_R=ratio(net, len(rows)),
                half_pip_R=alt, max_dd_R=float((np.maximum.accumulate(path)-path).max()),
                upper_net_R=net+1.45*misses,
                first_stops=len(first_stops), first_stop_gross_R=float(first_stops.gross.sum()),
                median_first_spread_pips=float(rows.spread_points.median()/10) if len(rows) else None,
                median_risk_pips=float(rows.risk_pips.median()) if len(rows) else None,
                median_first_fraction=float(rows.first_fraction.median()) if len(rows) else None,
                median_est_fraction=float(rows.est_fraction.median()) if len(rows) else None,
                median_atr_pips=float(rows.atr_pips.median()) if len(rows) else None)


def profile(pool, mask):
    hits = int(pool.outcome.eq('target').sum())
    missing = int(pool.outcome.isna().sum())
    group = pool.loc[mask]
    rest = hit_bounds(pool.loc[~mask], hits, missing)
    info = hit_bounds(group, hits, missing)
    if len(group) and rest['n']:
        info['hit_rate_minus_rest_pp'] = [
            100*(info['hit_rate'][i]-rest['hit_rate'][1-i]) for i in (0, 1)]
    else:
        info['hit_rate_minus_rest_pp'] = None
    by_quarter = group.loc[group.outcome.notna()].groupby('quarter').gross
    totals = by_quarter.sum()-.05*by_quarter.size()
    info.update(checked_returns=economics(group), represented_quarters=len(totals),
                positive_quarters=int((totals > 0).sum()))
    return info


def shift(annual):
    """Symmetric decomposition of the change in checked hit rate, one factor at a time."""
    if any(not item['checked'] for year in annual for item in year):
        return None
    parts = []
    for year in annual:
        counts = np.array([item['checked'] for item in year])
        rates = np.array([item['targets'] for item in year])/counts
        parts.append((counts/counts.sum(), rates))
    (w0, r0), (w1, r1) = parts
    return dict(mix_pp=float(50*((w1-w0) @ (r0+r1))),
                within_pp=float(50*((r1-r0) @ (w0+w1))))


def summarize(panel):
    pools = {'pooled': panel, **{str(y): panel.loc[panel.year == y] for y in YEARS}}
    overall = {k: profile(pool, np.ones(len(pool), dtype=bool)) for k, pool in pools.items()}
    agreement = {arm: {k: profile(pool, pool[arm]) for k, pool in pools.items()}
                 for arm in gate_audit.ARMS}
    groups, shifts, consistent = {}, {}, []
    for factor, levels in LEVELS.items():
        key = factor+'_group' if factor in MEASURES else factor
        check(panel[key].isin(levels).all(), 'Unknown pre-entry group')
        groups[factor] = {}
        for level in levels:
            cards = {k: profile(pool, pool[key].eq(level)) for k, pool in pools.items()}
            groups[factor][level] = cards
            annual = [cards[str(y)] for y in YEARS]
            if cards['pooled']['positive_quarters'] > 4 and all(
                card['hit_rate_minus_rest_pp'] is not None and card['hit_rate_minus_rest_pp'][0] > 0
                and card['checked_returns']['net_R'] > 0 and card['checked_returns']['half_pip_R'] > 0
                for card in annual):
                consistent.append([factor, level])
        shifts[factor] = shift([[groups[factor][level][str(y)] for level in levels] for y in YEARS])
    return dict(overall=overall, agreement=agreement, groups=groups,
                checked_rate_change=shifts, consistent_groups=consistent)


def run(paths, manifest=None):
    manifest = manifest or history.saved_batch()
    end = history.DEVELOPMENT_END
    archive, m, h, _ = history.join_history(manifest, end)
    d, x, _ = history.candidates(archive, m, h, end)
    dev, cuts = partition(features(d, m, h))
    frozen = gate_audit.annual_rows(d, x, history.labels(d, m, archive))
    check(np.array_equal(dev[['entry', 'sign']], frozen[['entry', 'sign']]),
          'Annual identities changed')
    for arm in gate_audit.ARMS:
        dev[arm] = frozen[arm].to_numpy()
    cases = quotes.universe()
    check(np.array_equal(dev.entry, [case.entry for case in cases])
          and np.array_equal(dev.sign, [case.side for case in cases]), 'Reader identities changed')
    coverage, checked = quotes.read_batches(paths, cases)
    panel = attach(dev, checked)
    report = dict(protocol='loss_diagnostic.md', coverage=coverage, cutoffs=cuts,
                  source='Verified quotes only. Unknowns retained in coverage bounds.',
                  **summarize(panel))
    return report, panel


def save(report, panel):
    private = s.ROOT.parent/'private'
    check(not private.is_symlink(), 'Expected local private directory')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=private, prefix='loss-diagnostic-'))
    panel.to_csv(folder/'observations.csv', index=False)
    (folder/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    (folder/'report.html').write_text(render(report), encoding='utf-8')
    return folder


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--mt5', action='store_true', help='Read existing 310 exports only')
    source.add_argument('--files', type=Path, nargs='+')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--save', action='store_true', help='Write an ignored private diagnostic')
    args = parser.parse_args()
    try:
        paths = sorted(quotes.FILES.glob(quotes.NAME+'_*.csv')) if args.mt5 else args.files
        result, panel = run(paths, args.manifest)
        if args.save:
            folder = save(result, panel)
            print('Private results in', folder.relative_to(s.ROOT.parent.parent), file=sys.stderr)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        sys.exit('Loss diagnostic stopped. '+str(exc))
