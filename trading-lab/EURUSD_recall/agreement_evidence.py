"""Cross-check the two original Agreement archives against local MT5 summaries."""
import json
import sys

import development_quotes as dev
from entry_retest import payoff
import recovery
from study import np, pd

check = dev.require


def earlier(saved, paths):
    cases = dev.universe()
    _, checked, raw = dev.checked_batches(paths, cases, dev.HEADER, dev.validate)
    ids = [i for i, case in enumerate(cases, 1)
           if pd.Timestamp(case.entry, unit='s').year == 2025]
    check(len(saved) == len(ids) == 153, 'Wrong 2025 population')
    rows = []
    for i, s in zip(ids, saved.itertuples()):
        case = cases[i-1]
        check(case.entry == s.entry and case.side == (1 if s.direction == 'long' else -1),
              'Wrong 2025 signal identity')
        if i not in checked:
            rows.append((None, None, None, None))
            continue
        q = checked[i]
        trace = dict(zip(dev.FIELDS, raw[i].split(',')))
        target = s.move_scaled_tp_R
        check(target*4 in range(3, 11), 'Invalid archived target')
        # The reader keeps measuring excursion until the first stop or deadline,
        # even after a 1.5R touch. A later stop must never erase a prior target.
        scaled = (target if float(trace['before_stop_mfe_R']) >= target-dev.EPS
                  else float(trace['stop_or_final_R']))
        rows.append((q.outcome, q.risk_pips, q.gross, scaled))
    return pd.DataFrame(rows, columns=['original', 'risk_pips', 'fixedR', 'scaledR'])


def later(saved):
    q = recovery.read_quotes(['--with-risk', '--mt5'])
    identity = pd.DataFrame(dict(time=saved.entry, side=np.where(saved.direction.eq('long'), 'BUY', 'SELL'),
                                 rf2=saved.RF2, agreement=saved.agreement,
                                 expanded=saved.top_decile_exception, move=saved.move_scaled_tp_R,
                                 payoff=saved.expected_payoff_tp_R))
    recovery.align_quotes(identity, q)
    return q[['original', 'risk_pips', 'fixedR', 'scaledR']]


def observations():
    frames = []
    for year in (2025, 2026):
        saved = recovery.archive(year)
        q = earlier(saved, sorted(dev.FILES.glob(dev.NAME+'_*.csv'))) if year == 2025 else later(saved)
        stamp = pd.to_datetime(saved.entry, unit='s')
        check(stamp.dt.year.eq(year).all() and stamp.is_monotonic_increasing
              and stamp.is_unique and len(q) == len(saved) == 153, 'Archive mismatch')
        frames.append(q.assign(year=year, month=stamp.dt.strftime('%Y-%m'), take=saved.agreement))
    return pd.concat(frames, ignore_index=True)


def card(frame, months):
    keep = frame[frame['take']]
    check(len(keep) and keep.original.isin(['target', 'stop', 'timeout']).all()
          and np.isfinite(keep[['fixedR', 'scaledR', 'risk_pips']]).all().all()
          and keep.risk_pips.gt(0).all(), 'Incomplete selected quote evidence')
    check(frame.month.isin(months).all() and frame.month.is_monotonic_increasing,
          'Unmatched calendar months')
    hits = int(keep.original.eq('target').sum())
    total = int(frame.original.eq('target').sum())
    unknown = int(frame.original.isna().sum())
    report = dict(candidates=len(frame), checked=len(frame)-unknown, selections=len(keep), hits=hits,
                  precision=hits/len(keep), total_targets=[total, total+unknown],
                  recall=[hits/(total+unknown), hits/total] if total else None)
    for key in ('fixedR', 'scaledR'):
        gross = keep[key]
        costs = {'extra_005R': .05, 'half_pip': .5/keep.risk_pips, 'one_pip': 1/keep.risk_pips}
        result = dict(gross_R=float(gross.sum()),
                      break_even_extra_pips=float(gross.sum()/(1/keep.risk_pips).sum())
                      if gross.sum() >= 0 else None)
        for name, cost in costs.items():
            net = gross-cost
            by_month = net.groupby(keep.month).sum().reindex(months, fill_value=0.)
            result[name] = dict(**payoff(net.to_numpy()),
                                without_best_trade_R=float(net.sum()-net.max()),
                                without_best_month_R=float(net.sum()-by_month.max()),
                                positive_months=int((by_month > 0).sum()),
                                active_months=keep.month.nunique(), months=len(months))
        report[key] = result
    return report


def run():
    frame = observations()
    months = pd.period_range('2025-01', '2026-11', freq='M').astype(str)
    scores = {'2025': card(frame[frame.year == 2025], months[:12]),
              '2026': card(frame[frame.year == 2026], months[12:]),
              'pooled': card(frame, months)}
    for key in ('fixedR', 'scaledR'):
        candidate = scores['pooled'][key]
        candidate['passes_cost_and_concentration_checks'] = all(
            min(scores[y][key][cost]['net_R'] for y in scores) > 0
            and candidate[cost]['without_best_trade_R'] > 0
            and candidate[cost]['without_best_month_R'] > 0
            for cost in ('extra_005R', 'half_pip'))
    return scores


if __name__ == '__main__':
    try:
        print(json.dumps(run(), indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        sys.exit('Incomplete Agreement evidence. Check the frozen files and local MT5 exports.'
                 if isinstance(exc, OSError) else str(exc))
