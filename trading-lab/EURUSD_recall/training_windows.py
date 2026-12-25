"""Development-only Agreement training-window study. See training_windows.md."""
import argparse
from itertools import product
import json
from pathlib import Path
import sys

import chronology as c
from chronology import check, history, np, pd


END = history.DEVELOPMENT_END.value // 10**9
MONTHS = {'expanding': None, 'rolling_12': 12, 'rolling_24': 24}
ANNUAL = tuple(pd.period_range('2024', '2025', freq='Y'))
QUARTERLY = tuple(pd.period_range('2024Q2', '2025Q4', freq='Q'))


def windows(period):
    check(period in ANNUAL + QUARTERLY, 'Outside the development schedule')
    return ('expanding', 'rolling_12') if period == ANNUAL[0] else tuple(MONTHS)


def fold(d, features, labels, period, name):
    """Restrict fit rows only. Indicators still have their full warm-up."""
    check(name in windows(period), 'Incomplete training window')
    check(d.index.equals(pd.RangeIndex(len(d))) and features.index.equals(d.index)
          and labels.index.equals(d.index) and d.entry.is_monotonic_increasing
          and d.entry.is_unique and (d.known_by < END).all(), 'Invalid development inputs')
    cal = period.start_time - pd.DateOffset(months=12)
    months = MONTHS[name]
    first = cal - pd.DateOffset(months=months) if months else pd.Timestamp('2021-02-02')
    omitted = int(d.entry.searchsorted(first.value // 10**9))
    panel, x, y = [frame.iloc[omitted:].reset_index(drop=True) for frame in (d, features, labels)]
    bounds = [t.value // 10**9 for t in (cal, period.start_time, (period+1).start_time)]
    indices = c.period_split(panel, *bounds, limit=END)
    scores, meta = c.score_partition(panel, x, y, period.year, indices)
    scores = scores.assign(period=str(period), window=name)
    meta.update(period=str(period), window=name, fit_start=str(first.date()),
                calibration_start=str(cal.date()), omitted_older=omitted)
    return scores, meta


def predictions(d, x, labels):
    """Keep predictions separate from outcomes until all fits are complete."""
    runs = [fold(d, x, labels, period, name)
            for period in ANNUAL + QUARTERLY for name in windows(period)]
    scores = pd.concat([rows for rows, _ in runs], ignore_index=True)
    check(not scores.duplicated(['period', 'window', 'entry']).any(), 'Repeated score')
    annual = scores.loc[scores.period == '2025']
    first_quarter = scores.loc[scores.period == '2025Q1']
    april = pd.Timestamp('2025-04-01').value // 10**9
    for name in MONTHS:
        a = annual.loc[(annual.window == name) & (annual.entry < april)]
        q = first_quarter.loc[first_quarter.window == name]
        for key in ('entry', 'sign', 'role', 'rf_score', 'rf_cut', 'rf2', 'agreement'):
            check(np.array_equal(a[key], q[key]), 'January fits disagree on '+key)
        for key in ('lr_score', 'lr_cut'):
            check(np.allclose(a[key], q[key], atol=1e-12, rtol=0), 'January fits disagree on '+key)
    saved = c.recovery.archive(2025)
    ref = annual.loc[(annual.window == 'rolling_12') & (annual.role == 'test')]
    check(np.array_equal(ref.entry, saved.entry)
          and np.array_equal(ref.sign, np.where(saved.direction.eq('long'), 1, -1))
          and np.array_equal(ref.rf_score, saved.RF2_score)
          and np.allclose(ref.lr_score, saved.logistic_score, atol=1e-11, rtol=0)
          and np.array_equal(ref.rf2, saved.RF2) and np.array_equal(ref.agreement, saved.agreement),
          'Could not reproduce the archived 2025 decisions')
    return scores, [info for _, info in runs]


def matched(d, labels, scores, periods, names):
    """Join every policy to the same chronological population, including rejects."""
    start, end = periods[0].start_time, (periods[-1]+1).start_time
    dates = pd.to_datetime(d.entry, unit='s')
    rows = d.loc[dates.between(start, end, inclusive='left'), ['entry', 'sign']].join(labels)
    rows['quarter'] = dates.loc[rows.index].dt.to_period('Q').astype(str)
    test = scores.loc[(scores.role == 'test') & scores.period.isin(map(str, periods))]
    for name in names:
        picks = test.loc[test.window == name]
        check(np.array_equal(rows.entry, picks.entry) and np.array_equal(rows.sign, picks.sign),
              'Unmatched test opportunities')
        rows[name] = picks.agreement.to_numpy()
        rows[name+'_rf2'] = picks.rf2.to_numpy()
    return rows.reset_index(drop=True)


def bounds(values):
    return [float(np.min(values)), float(np.max(values))]


def paired(rows, name):
    """Exact differences for shared resolutions of the eight or fewer uncertain candles."""
    old, new = (rows[k].to_numpy() for k in ('expanding', name))
    ambiguous = rows.outcome.eq('ambiguous').to_numpy()
    target = rows.outcome.eq('target').to_numpy()
    n = int(ambiguous.sum())
    check(n <= 8 and target.any() and old.any() and new.any(), 'Unexpected paired sample')
    scenarios = np.array(list(product([False, True], repeat=n)), dtype=bool)
    hits = np.tile(target, (len(scenarios), 1))
    hits[:, ambiguous] = scenarios
    a, b = hits[:, old].sum(axis=1), hits[:, new].sum(axis=1)
    gross = np.tile(rows.r_low.to_numpy(dtype=float), (len(scenarios), 1))
    gross[:, ambiguous] = np.where(scenarios, rows.r_high.to_numpy()[ambiguous], gross[:, ambiguous])
    weight = new.astype(int) - old.astype(int)
    delta = (gross-.05)*weight
    leave_out = {}
    for quarter in rows.quarter.unique():
        keep = rows.quarter.ne(quarter).to_numpy()
        leave_out[quarter] = bounds(delta[:, keep].sum(axis=1))
    changes = {}
    for key, mask in [('retained', new & old), ('added', new & ~old), ('removed', old & ~new)]:
        changes[key] = dict(entries=int(mask.sum()), targets=int(target[mask].sum()),
                            ambiguous=int(ambiguous[mask].sum()),
                            net_R=bounds((gross[:, mask]-.05).sum(axis=1)))
    return dict(scenarios=len(scenarios), changes=changes,
                precision_pp=bounds(100*(b/new.sum() - a/old.sum())),
                recall_pp=bounds(100*(b-a)/hits.sum(axis=1)),
                net_005R=bounds(delta.sum(axis=1)),
                net_half_pip=bounds(((gross-.5/rows.risk_pips.to_numpy())*weight).sum(axis=1)),
                net_005R_without_quarter=leave_out)


def report(rows, names):
    rules = tuple(names) + tuple(k+'_rf2' for k in names)
    result = c.scorecard(rows, rules)
    result['paired_vs_expanding'] = {name: paired(rows, name) for name in names[1:]}
    return result


def criteria(primary):
    difference = primary['paired_vs_expanding']['rolling_12']
    control = primary['rules']['expanding']['low']['extra_005R']
    candidate = primary['rules']['rolling_12']
    stress = candidate['low']['extra_005R']
    return dict(sample=candidate['selected'] >= 30,
                precision=difference['precision_pp'][0] > 0,
                recall=difference['recall_pp'][0] > 0,
                positive_R=stress['net_R'] > 0,
                positive_pips=candidate['low']['extra_half_pip']['net_R'] > 0,
                drawdown=stress['max_dd_R'] <= control['max_dd_R'])


def run(manifest):
    d, x, labels, calendar = history.load(manifest, end=history.DEVELOPMENT_END)
    check(len(d) == 749 and not calendar['earlier']['unresolved_dates'], 'Incomplete history')
    scores, folds = predictions(d, x, labels)
    samples = {'annual_2024_25': ANNUAL, 'annual_2024': ANNUAL[:1],
               'annual_2025': ANNUAL[1:], 'quarterly': QUARTERLY}
    reports, evidence = {}, {'scores': scores}
    for key, periods in samples.items():
        names = windows(periods[0])
        rows = matched(d, labels, scores, periods, names)
        reports[key] = report(rows, names)
        if key != 'annual_2024_25':
            evidence[key] = rows
    primary = reports['annual_2024_25']
    check(primary['candidates'] == 310 and primary['ambiguous'] == 8
          and reports['quarterly']['candidates'] == 271, 'Development population changed')
    checks = criteria(primary)
    summary = dict(protocol='training_windows.md', history=len(d), end_exclusive='2026-01-01',
                   calibration_months=12, fixed_target_R=1.5, extra_R=.05, alternative_pips=.5,
                   folds=folds, reports=reports, primary_checks=checks, passed=all(checks.values()))
    return summary, evidence


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, help='Default is the single saved earlier export')
    parser.add_argument('--save', action='store_true', help='Retain private scores and comparisons')
    args = parser.parse_args()
    try:
        summary, evidence = run(args.manifest or history.saved_batch())
        if args.save:
            folder = c.save(summary, evidence, prefix='training-windows-')
            print('Private results saved in', folder.relative_to(c.s.ROOT.parent.parent), file=sys.stderr)
        print(json.dumps(summary, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        sys.exit('Training-window comparison stopped. '+str(exc))
