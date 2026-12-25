"""Offline Agreement plus RF2-reject recovery. See recovery.md for the locked plan."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import study as s
from study import np, pd
from followthrough import require, split


FEATURES = ['ema_slope_8h', 'same_slot_ticks', 'signed_body', 'range_6']
RULES = ('rf2', 'agreement', 'expanded', 'recovery', 'combined')
EXTRA_R = 0.05
MIN_ADDITIONS = 10
ARCHIVES = {
    2025: 'c111736e693555d370a2a46b45ceb3baad39741f4c513b4c86dc56d3f071f6cb',
    2026: 'd5f0a376940805b8c31b6f842cb8cb9722c99f3de5484fcb70c97cb70ee15ce7',
}
# Recorded using only pre-evaluation bars. Check the RF2 rejection group as
# well as the numerical cutoff to detect a change in the local forest build.
LOCKS = {
    2025: (0.29109840777351215, 'f037ce20ca62bd52eddcc0a45674e0d4778cdb1181e7c542703b83d7d09352df'),
    2026: (0.2097024724669275, 'ce18fe154989bab97977481c6e9be250f59e417d2346abf9cfd9366e478ea997'),
}


def fit_and_lock(d, X, year):
    """Use earlier years only. Calibration labels play no part in the cutoff."""
    fit, cal, ev = split(d, year)
    train = fit[d.outcome.iloc[fit].isin(['stop', 'target', 'timeout']).to_numpy()]
    require(d.known_by.iloc[train].max() < d.entry.iloc[cal].min(), 'Training labels overlap')
    past = X.iloc[:ev[0]]
    labels = d.iloc[train]
    model = s.make_pipeline(s.StandardScaler(), s.LogisticRegression(C=0.1, max_iter=1000))
    model.fit(past.iloc[train][FEATURES], labels.outcome.eq('target').astype(int))

    # This RF2 fit defines the calibration group only. The evaluation year's
    # Agreement and RF2 flags always come from the archived decision ledger.
    rf = s.score_models(past, train, labels, cal)['RF2']
    rf_cut = s.threshold(rf, cal, 1/3)
    skipped = cal[rf[cal] < rf_cut]
    require(len(skipped) > 0, 'No RF2 rejects for calibration')
    scores = model.predict_proba(past.iloc[skipped][FEATURES])[:, 1]
    require(np.isfinite(scores).all(), 'Invalid calibration scores')
    cut = s.threshold(scores, np.arange(len(scores)), .10)
    identities = d.entry.iloc[skipped].to_numpy(dtype='<i8').tobytes()
    meta = dict(fit_years=sorted(labels.year.unique().tolist()), fitted=len(train),
                positives=int(labels.outcome.eq('target').sum()), excluded=len(fit)-len(train),
                calibration_year=year-1, calibration_rows=len(cal), rf2_rejected=len(skipped),
                recovery_selected=int((scores >= cut).sum()), cutoff=cut, rf2_cut=rf_cut,
                calibration_group_sha256=hashlib.sha256(identities).hexdigest())
    return model, meta


def archive(year):
    path = s.OUT / f'all_{year}.csv'
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ARCHIVES[year],
            'Expected the original evaluation decisions and target assignments')
    return pd.read_csv(path, float_precision='round_trip')


def select(rf2, agreement, scores, cutoff):
    require(np.isfinite(scores).all() and np.isfinite(cutoff) and
            ((scores >= 0) & (scores <= 1)).all() and 0 <= cutoff <= 1, 'Invalid recovery score')
    require(not (agreement & ~rf2).any(), 'Agreement must be a subset of RF2')
    additions = ~rf2 & (scores >= cutoff)
    return additions, agreement | additions


def decisions(d, X, year, model, cutoff, saved):
    ev = np.flatnonzero(d.year == year)
    signals = d.iloc[ev]
    require(len(saved) == len(ev) and saved.entry.is_unique and saved.entry.is_monotonic_increasing,
            'Invalid evaluation universe')
    for key in ['entry', 'direction', 'broker_time', 'last_input_m15', 'last_input_h1']:
        require(np.array_equal(saved[key], signals[key]), 'Signal identity mismatch: ' + key)
    scores = model.predict_proba(X.iloc[ev][FEATURES])[:, 1]
    rf, agree = saved.RF2.to_numpy(), saved.agreement.to_numpy()
    add, combined = select(rf, agree, scores, cutoff)
    return pd.DataFrame(dict(time=saved.entry, month=saved.month, side=np.where(
        signals.direction.eq('long'), 'BUY', 'SELL'), rf2=rf, agreement=agree,
        expanded=saved.top_decile_exception, move=saved.move_scaled_tp_R,
        payoff=saved.expected_payoff_tp_R, recovery_score=scores, cutoff=cutoff,
        recovery=add, combined=combined))


def locked_decisions(d, X, year):
    model, meta = fit_and_lock(d, X, year)
    cutoff, group = LOCKS[year]
    require(meta['calibration_group_sha256'] == group and abs(meta['cutoff'] - cutoff) <= 1e-12,
            'Calibration changed. Check the pinned environment before comparing results.')
    saved = archive(year)
    frame = decisions(d, X, year, model, cutoff, saved)
    return frame, meta, saved


def read_quotes(paths):
    reader = s.ROOT.parent / 'recovery-quotes.cjs'
    proc = subprocess.run(['node', str(reader), *paths], capture_output=True,
                          text=True, timeout=30, check=False)
    require(proc.returncode == 0, 'Quote validation failed. Check all Skipped107 batches with report-153.cjs.')
    return pd.DataFrame(json.loads(proc.stdout))


def align_quotes(frame, quotes):
    require(len(frame) == len(quotes) == 153 and quotes.time.is_unique and
            quotes.time.is_monotonic_increasing, 'Need 153 unique chronological summaries')
    for key in ['time', 'side', 'rf2', 'agreement', 'expanded', 'move', 'payoff']:
        require(np.array_equal(frame[key], quotes[key]), 'Quote identity mismatch: ' + key)
    require(quotes.original.isin(['target', 'stop', 'timeout']).all() and
            np.isfinite(quotes[['fixedR', 'scaledR']].to_numpy()).all(), 'Unresolved outcome')
    return frame.assign(**{key: quotes[key].to_numpy() for key in ['original', 'fixedR', 'scaledR']})


def payoff(values):
    """Signal-order drawdown starts at zero. Each value is already spread-adjusted."""
    equity = np.r_[0., np.cumsum(np.asarray(values) - EXTRA_R)]
    return dict(net_R=float(equity[-1]), max_dd_R=float((np.maximum.accumulate(equity) - equity).max()),
                before_extra_R=float(np.sum(values)), stress_010_R=float(np.sum(values) - .10*len(values)))


def quote_scorecard(frame):
    hits = frame.original.eq('target')
    missed_hits = int((hits & ~frame.rf2).sum())
    require(hits.any() and missed_hits > 0, 'No targets in the recovery pool')
    cards = {}
    for name in RULES:
        take = frame[name]
        n, w = int(take.sum()), int((hits & take).sum())
        extra_hits = int((hits & take & ~frame.rf2).sum())
        cards[name] = dict(taken=n, hits=w, precision=w/n if n else None,
                           recall_all=w/int(hits.sum()), recovered=extra_hits,
                           recall_skipped=extra_hits/missed_hits,
                           fixed=payoff(frame.fixedR[take]), scaled=payoff(frame.scaledR[take]))
    return cards


def compare(cards):
    base, new, add = (cards[k] for k in ['agreement', 'combined', 'recovery'])
    criteria = dict(higher_precision=new['precision'] > base['precision'],
                    higher_recall=new['recall_all'] > base['recall_all'],
                    combined_positive=new['scaled']['net_R'] > 0,
                    additions_positive=add['scaled']['net_R'] > 0,
                    minimum_additions=add['taken'] >= MIN_ADDITIONS)
    return dict(criteria=criteria, preliminary_pass=all(criteria.values()),
                precision_pp=100*(new['precision'] - base['precision']),
                recall_pp=100*(new['recall_all'] - base['recall_all']),
                scaled_delta_R=new['scaled']['net_R'] - base['scaled']['net_R'],
                scaled_dd_change_R=new['scaled']['max_dd_R'] - base['scaled']['max_dd_R'])


def earlier_scorecard(frame, saved):
    """Candle scenarios only. Keep ambiguous labels and timeout marks explicit."""
    cards = {}
    for name in RULES:
        keep = frame[name].to_numpy()
        stats = s.counts(saved.original_result.to_numpy(), keep)
        for bound in ('low', 'high'):
            stats['scaled_' + bound] = payoff(saved['move_scaled_R_' + bound].to_numpy()[keep])
        cards[name] = stats
    return cards


def paired_months(frame):
    months, ids = np.unique(frame.month.to_numpy(), return_inverse=True)
    draws = np.random.default_rng(20261225).integers(len(months), size=(10000, len(months)))

    def total(x):
        return np.bincount(ids, weights=x, minlength=len(months))[draws].sum(axis=1)

    def ratio(a, b):
        return np.divide(a, b, out=np.full_like(a, np.nan), where=b > 0)

    def interval(x):
        valid = x[np.isfinite(x)]
        bounds = np.percentile(valid, [2.5, 97.5]).tolist() if len(valid) else [None, None]
        return dict(percentiles=bounds, undefined=len(x)-len(valid))

    hits = frame.original.eq('target')
    a, b = frame.agreement, frame.combined
    aw, bw = total(a & hits), total(b & hits)
    return dict(months=len(months), draws=len(draws),
                precision_pp=interval(100*(ratio(bw, total(b)) - ratio(aw, total(a)))),
                recall_pp=interval(100*ratio(bw-aw, total(hits))),
                scaled_delta_R=interval(total((frame.scaledR - EXTRA_R) * frame.recovery)))


def run(paths):
    d, m, h = s.inputs()
    X = s.context(d, m, h)
    early, prior_lock, prior = locked_decisions(d, X, 2025)
    current, lock, _ = locked_decisions(d, X, 2026)
    # No quote outcomes are loaded until both decision vectors are final.
    ledger = align_quotes(current, read_quotes(paths))
    cards = quote_scorecard(ledger)
    report = dict(protocol='recovery.md', features=FEATURES, extra_R=EXTRA_R,
                  candle_2025=dict(calibration=prior_lock, rules=earlier_scorecard(early, prior)),
                  quotes_2026=dict(calibration=lock, candidates=len(ledger),
                                   targets=int(ledger.original.eq('target').sum()),
                                   missed_targets=int((~ledger.rf2 & ledger.original.eq('target')).sum()),
                                   rules=cards, vs_agreement=compare(cards),
                                   paired_months=paired_months(ledger)))
    return report, early, ledger


def save(report, early, ledger):
    private = s.ROOT.parent / 'private'
    require(not private.is_symlink(), 'Use a local private output directory')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='recovery-v1-', dir=private))
    early.to_csv(folder/'decisions-2025.csv', index=False)
    ledger.to_csv(folder/'decisions-2026.csv', index=False)
    (folder/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return folder


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exports', nargs='*', help='Skipped107 CSVs, defaults to the standard MT5 folder')
    cli.add_argument('--save', action='store_true', help='Write private per-entry scores and summary')
    args = cli.parse_args()
    try:
        summary, earlier, evaluation = run(args.exports or ['--mt5'])
        print(json.dumps(summary, indent=2, allow_nan=False))
        if args.save:
            print('Saved', save(summary, earlier, evaluation).relative_to(s.ROOT.parent.parent),
                  file=sys.stderr)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit('Recovery comparison stopped. ' + str(exc))
