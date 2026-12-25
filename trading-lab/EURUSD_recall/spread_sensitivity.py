"""Fixed 2024–25 EMA entries on bid candles with archived and zero spreads."""
import json

import study as s
from study import np, pd
from entry_retest import payoff, price, require
from verify import reference


EXTRA_R = .05


def replay(entries, candles):
    """Check the vectorized 1.5R candle replay independently at price levels."""
    require(entries.entry.is_unique and entries.entry.is_monotonic_increasing
            and entries.sign.isin([-1, 1]).all() and entries.atr14.gt(0).all()
            and np.isfinite(entries[['atr14', 'boundary']]).all().all(),
            'Invalid development signals')
    # price checks all 20 timestamps before calling targets.replay_bars.
    result = price(entries, candles)
    bars = list(candles[['open', 'high', 'low', 'close', 'spread']].itertuples(index=False))
    for signal, row in zip(entries.itertuples(), result.itertuples()):
        window = bars[signal.i:signal.i+20]
        opening = window[0].open + (window[0].spread if signal.sign > 0 else 0.)
        risk = max(.75*signal.atr14, signal.sign*(opening-signal.boundary))
        label, slot, low = reference(window, signal.sign, opening, risk, 1.5)
        high = 1.5 if label == 'ambiguous' else low
        require(row.outcome == label and row.exit_bar == slot
                and abs(row.risk_pips-risk*1e4) < 1e-9
                and abs(row.r_low-low) < 1e-9 and abs(row.r_high-high) < 1e-9,
                'Price-level replay mismatch')
    return result


def summarize(rows):
    gross = [float(rows.r_low.sum()), float(rows.r_high.sum())]
    paths = [payoff(x.to_numpy()-EXTRA_R) for x in (rows.r_low, rows.r_high)]
    return dict(targets=int(rows.outcome.eq('target').sum()),
                ambiguous=int(rows.outcome.eq('ambiguous').sum()),
                stops=int(rows.outcome.eq('stop').sum()),
                timeouts=int(rows.outcome.eq('timeout').sum()),
                net_R=gross, net_005R=[p['net_R'] for p in paths],
                max_dd_005R=[p['max_dd_R'] for p in reversed(paths)])


def compare(proxy, zero):
    """Use opposite endpoints to allow independent ordering of ambiguous bars."""
    require(len(proxy) and proxy.index.equals(zero.index), 'Unmatched candle scenarios')
    a, b = summarize(proxy), summarize(zero)
    change = dict(targets=[b['targets']-a['targets']-a['ambiguous'],
                           b['targets']+b['ambiguous']-a['targets']])
    for metric in ('net_R', 'net_005R'):
        change[metric] = [b[metric][0]-a[metric][1], b[metric][1]-a[metric][0]]
    return dict(candidates=len(proxy), proxy=a, zero_spread=b, zero_minus_proxy=change,
                risk_changed=int((proxy.risk_pips-zero.risk_pips).abs().gt(1e-7).sum()))


def run():
    """Hold all signal identities fixed. Keep both candle scenarios separate from quotes."""
    archive, m15, _ = s.inputs()
    rows = archive.loc[archive.year.isin([2024, 2025])]
    bars = m15.loc[m15.time < pd.Timestamp('2026-01-01')]
    require(rows.groupby('year').size().to_dict() == {2024: 157, 2025: 153},
            'Unexpected development population')
    entries = rows[['entry', 'sign', 'i', 'boundary', 'atr14']]
    proxy = replay(entries, bars)
    for col in ('outcome', 'exit_bar', 'r_low', 'r_high'):
        require(np.array_equal(proxy[col], rows[col]), 'Archived proxy replay changed')
    require(np.allclose(proxy.risk_pips, rows.initial_risk*1e4, rtol=0, atol=1e-9),
            'Archived risk changed')
    zero = replay(entries, bars.assign(spread=0.))
    return dict(source='M15 bid candles, fixed 1.5R target, all 2024–25 EMA entries',
                limits='Zero spread is artificial. Each replay uses its own initial risk. '
                       'Changes allow independent intrabar orderings.',
                pooled=compare(proxy, zero),
                annual={str(year): compare(proxy.loc[group.index], zero.loc[group.index])
                        for year, group in rows.groupby('year')})


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, allow_nan=False))
