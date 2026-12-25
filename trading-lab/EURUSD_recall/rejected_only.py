"""Walk-forward reconstruction and reject-only specialist. See rejected_only.md."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import recovery as base
from recovery import np, pd, s, require
from recovery_ranking import ranking, candle_ranking

# Recorded with all evaluation-year inputs removed. Pin the reconstructed
# group as well as the operating point, given the documented RF2 score drift.
LOCKS = {
    2025: (0.20439437853799367, '8615daccb3cb00523f555aab657284a02b1b6aaf5eaf9d1089f5fd56358a9f6e'),
    2026: (0.14493705110802685, '4a752f3097c15679a8e7e1abc4ec141e206b328c757597307a297cb49607efca'),
}


def seconds(period):
    # The study's integer seconds encode broker clock labels.
    return period.start_time.value // 1_000_000_000


def partition(d, calibration_start, scoring_start):
    """Allow only windows and labels fully available before each boundary."""
    ready = np.maximum(d.entry + 20 * 900, d.known_by)
    clear = d.outcome.isin(['target', 'stop', 'timeout'])
    fit = np.flatnonzero((ready < calibration_start) & clear)
    cal = np.flatnonzero((d.entry >= calibration_start) & (ready < scoring_start))
    require(len(fit) and len(cal), 'Empty history or calibration partition')
    require(d.outcome.iloc[fit].eq('target').nunique() == 2, 'Forest needs both classes')
    return fit, cal


def score_quarter(d, X, quarter):
    """Calibrate the upper third on a disjoint quarter before any scoring."""
    start, end = seconds(quarter), seconds(quarter + 1)
    fit, cal = partition(d, seconds(quarter - 1), start)
    test = np.flatnonzero((d.entry >= start) & (d.entry < end))
    require(len(test) > 0, 'Empty scoring quarter')
    # Keep the original RF2 implementation and seed. Only earlier fit labels
    # are passed in, and only calibration scores determine the threshold.
    scores = s.score_models(X.iloc[:test[-1]+1], fit, d.iloc[fit], cal)['RF2']
    require(np.isfinite(scores).all(), 'Missing forest scores')
    cut = s.threshold(scores, cal, 1/3)
    return pd.DataFrame(dict(entry=d.entry.iloc[test], quarter=str(quarter),
                             n_fit=len(fit), n_cal=len(cal), rf2_score=scores[test],
                             rf2_cut=cut, rf2=scores[test] >= cut))


def reconstruct(d, X):
    require(d.entry.is_monotonic_increasing and d.entry.is_unique and d.index.equals(X.index)
            and d.index.equals(pd.RangeIndex(len(d))), 'Expected aligned chronological inputs')
    quarters = pd.period_range('2023Q4', '2024Q4', freq='Q')
    history = pd.concat([score_quarter(d, X, q) for q in quarters], verify_integrity=True)
    expected = d.entry[(d.entry >= seconds(quarters[0])) & (d.entry < seconds(quarters[-1]+1))]
    require(history.entry.equals(expected), 'Incomplete walk-forward reconstruction')
    return history


def fit_specialist(d, X, history, year):
    """Train on earlier out-of-sample rejects, calibrate on the annual RF2 cohort."""
    year_start = seconds(pd.Period(str(year), freq='Y'))
    prior_start = seconds(pd.Period(str(year-1), freq='Y'))
    fit, cal = partition(d, prior_start, year_start)
    past = history.loc[history.entry < prior_start]
    require(past.entry.equals(d.entry.loc[past.index]), 'History identity mismatch')
    rejects = past.index[~past.rf2].to_numpy()
    train = np.intersect1d(fit, rejects)
    y = d.outcome.iloc[train].eq('target').astype(int)
    meta = dict(year=year, reconstructed=len(past), rejected=len(rejects),
                fitted=len(train), positives=int(y.sum()), excluded=len(rejects)-len(train))
    if y.nunique() < 2:
        require(year == 2025, 'Insufficient classes for specialist')
        return None, dict(meta, unavailable='Earlier rejects lack both classes')

    model = s.make_pipeline(s.StandardScaler(), s.LogisticRegression(C=0.1, max_iter=1000))
    model.fit(X.iloc[train][base.FEATURES], y)
    # These annual flags define the next year's cutoff. They are never used
    # as contemporaneous decisions in the calibration year.
    rf = s.score_models(X.iloc[:cal[-1]+1], fit, d.iloc[fit], cal)['RF2']
    cohort = cal[rf[cal] < s.threshold(rf, cal, 1/3)]
    identities = d.entry.iloc[cohort].to_numpy(dtype='<i8').tobytes()
    require(hashlib.sha256(identities).hexdigest() == base.LOCKS[year][1],
            'Calibration group differs from experiment 1')
    scores = model.predict_proba(X.iloc[cohort][base.FEATURES])[:, 1]
    require(np.isfinite(scores).all(), 'Invalid calibration probabilities')
    cut = s.threshold(scores, np.arange(len(scores)), .10)
    return model, dict(meta, calibration_year=year-1, calibration_rejects=len(cohort),
                       calibration_selected=int((scores >= cut).sum()), cutoff=cut)


def locked_decisions(d, X, history, year):
    cutoff, expected = LOCKS[year]
    prior = history.loc[history.entry < seconds(pd.Period(str(year-1), freq='Y'))]
    rejected = prior.entry[~prior.rf2].to_numpy(dtype='<i8').tobytes()
    require(hashlib.sha256(rejected).hexdigest() == expected, 'Reconstructed rejection group changed')
    model, meta = fit_specialist(d, X, prior, year)
    if model is None:
        return None, meta, None
    require(abs(meta['cutoff'] - cutoff) <= 1e-12, 'Specialist calibration changed')
    original, _, saved = base.locked_decisions(d, X, year)
    picks = base.decisions(d, X, year, model, cutoff, saved)
    for key in ['recovery_score', 'cutoff', 'recovery', 'combined']:
        picks['v1_' + key] = original[key]
    return picks, meta, saved


def first_model(frame):
    return frame.assign(**{k: frame['v1_' + k]
                           for k in ['recovery_score', 'cutoff', 'recovery', 'combined']})


def score_quotes(frame):
    cards = base.quote_scorecard(frame)
    v1 = first_model(frame)
    return dict(candidates=len(frame), targets=int(frame.original.eq('target').sum()),
                rules=cards, vs_agreement=base.compare(cards),
                paired_months=base.paired_months(frame), ranking=ranking(frame),
                v1_combined=base.quote_scorecard(v1)['combined'], v1_ranking=ranking(v1))


def run(paths):
    d, m, h = s.inputs()
    X = s.context(d, m, h)
    history = reconstruct(d, X)
    early, old_fit, saved = locked_decisions(d, X, history, 2025)
    current, fit, _ = locked_decisions(d, X, history, 2026)
    # Read the checked summaries only after all selection vectors are fixed.
    ledger = base.align_quotes(current, base.read_quotes(paths))
    earlier = dict(training=old_fit)
    if early is not None:
        early = early.assign(original=saved.original_result)
        earlier.update(rules=base.earlier_scorecard(early, saved), ranking=candle_ranking(early),
                       v1_combined=base.earlier_scorecard(first_model(early), saved)['combined'])
    folds = [dict(quarter=q, fit=int(g.n_fit.iat[0]), calibration=int(g.n_cal.iat[0]),
                  scored=len(g), rejected=int((~g.rf2).sum()))
             for q, g in history.groupby('quarter')]
    report = dict(protocol='rejected_only.md', features=base.FEATURES,
                  extra_R=base.EXTRA_R, folds=folds, candle_2025=earlier,
                  quotes_2026=dict(training=fit, **score_quotes(ledger)))
    return report, history, early, ledger


def save(report, history, early, ledger):
    private = s.ROOT.parent / 'private'
    require(not private.is_symlink(), 'Use a local private output directory')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='recovery-v2-', dir=private))
    history.to_csv(folder/'reconstructed-2023-24.csv', index=False)
    if early is not None:
        early.to_csv(folder/'decisions-2025.csv', index=False)
    ledger.to_csv(folder/'decisions-2026.csv', index=False)
    (folder/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return folder


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exports', nargs='*', help='Skipped107 CSVs, defaults to the standard MT5 folder')
    cli.add_argument('--save', action='store_true', help='Save private reconstruction and decisions')
    args = cli.parse_args()
    try:
        result = run(args.exports or ['--mt5'])
        print(json.dumps(result[0], indent=2, allow_nan=False))
        if args.save:
            print('Saved', save(*result).relative_to(s.ROOT.parent.parent), file=sys.stderr)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit('Rejected-only comparison stopped. ' + str(exc))
