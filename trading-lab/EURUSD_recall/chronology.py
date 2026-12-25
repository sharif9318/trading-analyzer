"""Annual expanding EURUSD benchmark. See chronology.md for the frozen protocol."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import expanded_history as history
from earlier_history import check, OVERLAP
from study import np, pd
import study as s
import reconstruct_signals
from entry_retest import card
from history_inventory import inventory
import recovery
import rf2_parity


YEARS = (2023, 2024, 2025, 2026)
STOP = reconstruct_signals.STOP.value // 10**9


def split(d, year):
    """All boundaries are integer seconds encoding broker clock labels."""
    check(year in YEARS, 'Year outside the locked study')
    prior, start, end = [pd.Timestamp(f'{y}-01-01').value // 10**9
                         for y in (year-1, year, year+1)]
    return period_split(d, prior, start, min(STOP, end))


def period_split(d, prior, start, end, limit=STOP):
    """Partition an input with its training start already applied."""
    check(prior < start < end <= limit <= STOP, 'Invalid period boundaries')
    check(d.index.equals(pd.RangeIndex(len(d))) and d.entry.is_unique
          and d.entry.is_monotonic_increasing and (d.entry+18000 < limit).all()
          and d.known_by.gt(d.entry).all()
          and d.year.eq(pd.to_datetime(d.entry, unit='s').dt.year).all(),
          'Invalid or reserved dates')
    ready = np.maximum(d.entry + 18000, d.known_by)
    fit = np.flatnonzero(ready < prior)
    cal = np.flatnonzero((d.entry >= prior) & (ready < start))
    test = np.flatnonzero((d.entry >= start) & (d.entry < end))
    check(len(fit) and len(cal) and len(test), 'Empty chronological partition')
    return fit, cal, test


def fold(d, features, labels, year):
    return score_partition(d, features, labels, year, split(d, year))


def score_partition(d, features, labels, year, indices):
    """Only the fit partition supplies labels. Calibration needs scores only."""
    fit, cal, test = indices
    ordered = np.concatenate(indices)
    check(all(len(part) for part in indices) and ordered.dtype.kind == 'i'
          and ordered[0] >= 0 and ordered[-1] < len(d) and (np.diff(ordered) > 0).all(),
          'Invalid partition indices')
    check(d.index.equals(features.index) and d.index.equals(labels.index)
          and list(features.columns) == s.FEATURES, 'Misaligned fold inputs')
    earlier = labels.outcome.iloc[fit]
    check(earlier.isin(['target', 'stop', 'timeout', 'ambiguous']).all(), 'Unknown training label')
    train = fit[earlier.ne('ambiguous').to_numpy()]
    y = labels.outcome.iloc[train].eq('target').astype(int)
    check(y.nunique() == 2, 'Insufficient training classes')
    use = np.r_[cal, test]
    fit_x, score_x = features.iloc[train], features.iloc[use]
    columns = ['breakout', 'h1_distance']
    forest, changes, _ = rf2_parity.refit(fit_x[columns], y, score_x[columns])
    model = s.make_pipeline(s.StandardScaler(), s.LogisticRegression(C=.1, max_iter=1000))
    model.fit(fit_x, y)
    lr = model.predict_proba(score_x)[:, 1]
    rf = forest['separate']
    ref = np.arange(len(cal))
    rf_cut = s.threshold(rf, ref, 1/3)
    lr_cut = s.threshold(lr, ref, 1/3)
    fused = forest['fused']
    alt = fused >= s.threshold(fused, ref, 1/3)
    picks = d.iloc[use][['entry', 'sign', 'year']].copy()
    picks['role'] = np.where(np.arange(len(use)) < len(cal), 'calibration', 'test')
    picks['fold'] = year
    picks['rf_score'], picks['rf_cut'] = rf, rf_cut
    picks['lr_score'], picks['lr_cut'] = lr, lr_cut
    picks['rf2'] = rf >= rf_cut
    picks['agreement'] = picks.rf2 & (lr >= lr_cut)
    picks['fused_gate_changed'] = alt != picks.rf2
    meta = dict(year=year, training=len(train), train_hits=int(y.sum()),
                ambiguous_excluded=len(fit)-len(train), calibration=len(cal), test=len(test),
                purged=int(test[0]-len(fit)-len(cal)), rf_cut=rf_cut, lr_cut=lr_cut,
                changed_trees=len(changes), changed_calibration=int(picks.fused_gate_changed.iloc[ref].sum()),
                changed_test=int(picks.fused_gate_changed.iloc[len(cal):].sum()))
    return picks, meta


def predict(d, features, labels):
    runs = [fold(d, features, labels, year) for year in YEARS]
    all_scores = pd.concat([p for p, _ in runs], ignore_index=True)
    evaluation = all_scores.loc[all_scores.role == 'test'].reset_index(drop=True)
    expected = d.loc[d.year.isin(YEARS)]
    check(np.array_equal(evaluation.entry, expected.entry) and len(evaluation) == 610
          and np.array_equal(evaluation.year, evaluation.fold), 'Unmatched annual predictions')
    return all_scores, evaluation, [info for _, info in runs]


def scorecard(rows, rules=('rf2', 'agreement')):
    check(rows.entry.is_monotonic_increasing and rows.entry.is_unique
          and rows.outcome.isin(['target', 'stop', 'timeout', 'ambiguous']).all()
          and rows.outcome.eq('target').any() and (rows.risk_pips > 0).all()
          and (rows.r_low <= rows.r_high).all()
          and np.isfinite(rows[['risk_pips', 'r_low', 'r_high']]).all().all()
          and all(rows[k].dtype == bool for k in rules),
          'Invalid scorecard inputs')
    return dict(candidates=len(rows), targets=int(rows.outcome.eq('target').sum()),
                ambiguous=int(rows.outcome.eq('ambiguous').sum()),
                rules={rule: card(rows, rule) for rule in rules})


def quote_comparison(picks, quotes):
    """Match original identities and exits, leaving the new selections independent."""
    saved = recovery.archive(2026)
    baseline = pd.DataFrame(dict(time=saved.entry, side=np.where(saved.direction.eq('long'), 'BUY', 'SELL'),
                                 rf2=saved.RF2, agreement=saved.agreement,
                                 expanded=saved.top_decile_exception, move=saved.move_scaled_tp_R,
                                 payoff=saved.expected_payoff_tp_R))
    checked = recovery.align_quotes(baseline, quotes)
    check(np.array_equal(picks.entry, checked.time)
          and np.array_equal(np.where(picks.sign == 1, 'BUY', 'SELL'), checked.side),
          'New predictions do not match the checked quote universe')
    rows = picks.assign(archived_agreement=checked.agreement.to_numpy(),
                        archived_rf2=checked.rf2.to_numpy(), outcome=checked.original.to_numpy(),
                        r_low=checked.fixedR.to_numpy(), r_high=checked.fixedR.to_numpy(),
                        risk_pips=quotes.risk_pips.to_numpy())
    report = scorecard(rows, ('archived_rf2', 'rf2', 'archived_agreement', 'agreement'))
    old, updated = rows.archived_agreement, rows.agreement
    report['agreement_changes'] = {}
    for group, mask in [('retained', old & updated), ('removed', old & ~updated),
                        ('added', ~old & updated)]:
        report['agreement_changes'][group] = dict(
            entries=int(mask.sum()), targets=int((mask & rows.outcome.eq('target')).sum()),
            net_R=float((rows.loc[mask, 'r_low']-.05).sum()))
    base, new = (report['rules'][k] for k in ('archived_agreement', 'agreement'))
    checks = dict(higher_precision=new['selected'] > 0 and
                  new['precision_low'] > base['precision_low'],
                  higher_recall=new['recall_low'] > base['recall_low'],
                  positive_R=new['low']['extra_005R']['net_R'] > 0,
                  positive_pips=new['low']['extra_half_pip']['net_R'] > 0)
    report.update(criteria=checks, descriptive_pass=all(checks.values()))
    return report, rows


def run(manifest, quote_paths=None):
    audit, flags = inventory(manifest)
    check(audit['status'] == 'structure_verified' and not flags.unresolved.any(),
          'Earlier signal inventory has unresolved calendar or horizon flags')
    d, x, labels, calendar = history.load(manifest)
    earlier = d.loc[d.entry < OVERLAP.value // 10**9]
    accepted = flags.loc[flags.ema_pass]
    check(all(np.array_equal(earlier[k], accepted[k]) for k in ('entry', 'sign')),
          'Expanded history differs from the earlier inventory')
    calendar['ema_candidates'] = audit['ema_candidates']
    scores, evaluation, folds = predict(d, x, labels)
    # Attach labels after locking every calibration cutoff and test prediction.
    candles = evaluation.join(labels.loc[d.year.isin(YEARS)].reset_index(drop=True))
    summary = dict(protocol='chronology.md', calendar=calendar, populations=history.COUNTS,
                   costs=dict(extra_R=.05, alternative_extra_pips=.5), fixed_target_R=1.5,
                   folds=folds, candles={str(y): scorecard(g) for y, g in candles.groupby('year')},
                   development_candles=scorecard(candles.loc[candles.year < 2026]), quotes_2026=None)
    evidence = {'calendar-review': flags, 'scores': scores, 'test-candles': candles}
    if quote_paths:
        quotes = recovery.read_quotes(['--with-risk', *quote_paths])
        test = evaluation.loc[evaluation.year == 2026].reset_index(drop=True)
        summary['quotes_2026'], evidence['test-quotes'] = quote_comparison(test, quotes)
    return summary, evidence


def save(summary, evidence, prefix='chronology-'):
    check(prefix in ('chronology-', 'training-windows-'), 'Unknown research output folder')
    private = s.ROOT.parent/'private'
    check(not private.is_symlink(), 'Expected a local private directory')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=prefix, dir=private))
    for name, frame in evidence.items():
        frame.to_csv(folder/(name+'.csv'), index=False)
    (folder/'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False)+'\n')
    return folder


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, help='Default is the single saved private export')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--mt5', action='store_true', help='Also verify the existing 2026 MT5 summaries')
    source.add_argument('--quotes', nargs='+', help='Alternatively supply the Skipped107 CSV files')
    parser.add_argument('--save', action='store_true', help='Retain private scores and scorecards')
    args = parser.parse_args()
    try:
        results, evidence = run(args.manifest or history.saved_batch(),
                                ['--mt5'] if args.mt5 else args.quotes)
        if args.save:
            folder = save(results, evidence)
            print('Private results saved in', folder.relative_to(s.ROOT.parent.parent), file=sys.stderr)
        print(json.dumps(results, indent=2, allow_nan=False))
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit('Chronological evaluation stopped. '+str(exc))
