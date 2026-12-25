"""A frozen half-R screen for the existing EURUSD breakout replay. See followthrough.md."""
from pathlib import Path
import argparse
import contextlib
import hashlib
import io
import json

from study import (np, pd, inputs, context, FEATURES, counts, score_models, threshold,
                   make_pipeline, StandardScaler, LogisticRegression, INP, OUT)
import targets
import check_quotes

DIGEST = "f61f600f0502a9f233028d3906d7d6e9254bd51e2ec89d6782ed879c967d2cf9"
ARMS = ["rf2", "agreement", "expanded", "followthrough"]
SHARES = (.50, .60, .70, .80, .90, 1.)
MIN_RECALL = .70
EXTRA_R = .05
EPS = 1e-10


def require(test, message):
    if not test:
        raise ValueError(message)


def half_labels(lo, hi):
    """Half-R labels. -1 denotes unknowable order within the stop candle."""
    lo, hi = np.asarray(lo), np.asarray(hi)
    require(np.isfinite(lo).all() and np.isfinite(hi).all() and
            (lo >= 0).all() and (hi >= lo - EPS).all(), 'Invalid favorable excursion')
    return np.where(lo >= .5 - EPS, 1, np.where(hi < .5 - EPS, 0, -1))


def choose_cut(v, outcomes):
    """Only pass calibrated-year RF2 selections. Use their original 1.50R outcomes."""
    require(len(v) > 0 and np.isfinite(v).all(), 'Calibration scores missing')
    require(len(v) == len(outcomes) and np.any(outcomes == 'target'),
            'Need at least one clear calibration target')
    rows = []
    for share in SHARES:
        cut = 0. if share == 1. else threshold(v, np.arange(len(v)), share)
        summary = counts(outcomes, v >= cut)
        rows.append(dict(share=share, cutoff=cut, **summary))
    options = [r for r in rows if r['recall_low'] >= MIN_RECALL]
    winner = max(options, key=lambda r: (r['precision_low'], r['recall_low'],
                                         r['selected'], r['share']))
    return winner, rows


def split(d, year):
    cstart = int(pd.Timestamp(f'{year - 1}-01-01', tz='UTC').timestamp())
    estart = int(pd.Timestamp(f'{year}-01-01', tz='UTC').timestamp())
    end = d.entry + 20 * 900
    fit = np.flatnonzero((d.year < year - 1) & (end < cstart))
    cal = np.flatnonzero((d.year == year - 1) & (end < estart))
    ev = np.flatnonzero(d.year == year)
    require(end.iloc[fit].max() < cstart <= d.entry.iloc[cal].min() and
            end.iloc[cal].max() < estart <= d.entry.iloc[ev].min(),
            'Overlapping labels at chronological split')
    return fit, cal, ev


def fit_and_lock(d, X, path, year):
    """Exclude all evaluation labels and entries from calibration and training."""
    fit, cal, ev = split(d, year)
    half = half_labels(path['mfe_low'][fit], path['mfe_high'][fit])
    certain = half >= 0
    train_ids = fit[certain]
    scaler_lr = make_pipeline(StandardScaler(), LogisticRegression(C=.1, max_iter=1000))
    scaler_lr.fit(X.loc[train_ids, FEATURES], half[certain])

    base_fit = fit[d.outcome.iloc[fit].ne('ambiguous').to_numpy()]
    past = score_models(X.iloc[:ev[0]], base_fit, d.iloc[base_fit], cal)
    forest_cut = threshold(past['RF2'], cal, 1/3)
    logistic_cut = threshold(past['logistic'], cal, 1/3)
    top_cut = threshold(past['RF2'], cal, .1)
    pool = cal[past['RF2'][cal] >= forest_cut]
    values = scaler_lr.predict_proba(X.loc[pool, FEATURES])[:, 1]
    best, grid = choose_cut(values, path['outcome'][pool, targets.BASE])
    return dict(
        training=dict(fit_years=sorted(d.year.iloc[fit].unique().tolist()),
                      candidates=len(fit), n_train=len(train_ids),
                      positive=int((half == 1).sum()), negative=int((half == 0).sum()),
                      ambiguous_excluded=int((~certain).sum()), features=FEATURES,
                      latest_label_bound_seconds=int(d.entry.iloc[fit].max() + 18000),
                      forest_rows=len(base_fit)),
        calibration=dict(year=year-1, candidates=len(cal), forest_picks=len(pool),
                         minimum_recall=MIN_RECALL, threshold=best['cutoff'],
                         winner=best, candidates_tested=grid, rf2_cut=forest_cut,
                         agreement_cut=logistic_cut, expanded_cut=top_cut,
                         latest_label_bound_seconds=int(d.entry.iloc[cal].max() + 18000)),
        evaluation_year=year, evaluation_start_seconds=int(d.entry.iloc[ev].min())
    ), scaler_lr, base_fit, cal, ev


def candle_summary(path, ev, frame, choices):
    """Bounds on all EMA entries. Recall here uses all 1.5R EMA hits."""
    arms = {'all_ema': np.ones(len(ev), dtype=bool)}
    arms.update({k: frame['take' if k == 'followthrough' else k].to_numpy(bool)
                 for k in ARMS})
    labels = path['outcome'][ev, targets.BASE]
    report = {}
    for name, mask in arms.items():
        pick = ev[mask]
        vals = counts(labels, mask)
        for prefix, ids in [('baseline', targets.BASE), ('move', choices[mask])]:
            for bound in ('low', 'high'):
                vals[f'{prefix}_R_{bound}'] = float(path[bound][pick, ids].sum())
        report[name] = vals
    return report


def evaluate_year(d, X, Z, path, year):
    opts, model, base_fit, cal, ev = fit_and_lock(d, X, path, year)
    cuts = opts['calibration']
    scores = score_models(X, base_fit, d.iloc[base_fit], cal)
    rf_score = scores['RF2'][ev]
    rf = rf_score >= cuts['rf2_cut']
    agree = rf & (scores['logistic'][ev] >= cuts['agreement_cut'])
    expand = agree | (rf & (rf_score >= cuts['expanded_cut']))
    score = model.predict_proba(X.loc[ev, FEATURES])[:, 1]
    take = rf & (score >= cuts['threshold'])
    choices, _, _, _ = targets.predict(year, d, X, Z, path)
    move_choice = choices['move_scaled']
    frame = pd.DataFrame(dict(
        entry_seconds=d.entry.iloc[ev].to_numpy(), score=score, take=take.astype(int),
        threshold=cuts['threshold'], rf2=rf.astype(int), rf2_score=rf_score,
        agreement=agree.astype(int), expanded=expand.astype(int),
        move_target_R=targets.LEVELS[move_choice],
        candle_1_5R=path['outcome'][ev, targets.BASE],
        candle_move_R_low=path['low'][ev, move_choice],
        candle_move_R_high=path['high'][ev, move_choice]))
    archived = pd.read_csv(OUT / f'all_{year}.csv', float_precision='round_trip')
    for a, b in [('entry_seconds', 'entry'), ('rf2', 'RF2'), ('agreement', 'agreement'),
                 ('expanded', 'top_decile_exception'), ('move_target_R', 'move_scaled_tp_R')]:
        np.testing.assert_array_equal(frame[a], archived[b])
    np.testing.assert_allclose(frame.rf2_score, archived.RF2_score, rtol=0, atol=1e-10)
    opts['candles'] = candle_summary(path, ev, frame, move_choice)
    return opts, frame


def quote_summary(frame, filename):
    require(hashlib.sha256(filename.read_bytes()).hexdigest() == DIGEST,
            'Expected the archived 46-case MT5 target summary')
    with contextlib.redirect_stdout(io.StringIO()):
        check_quotes.compare(check_quotes.read(filename))
    q = pd.read_csv(filename, float_precision='round_trip')
    selected = frame.loc[frame.rf2 == 1].reset_index(drop=True)
    for key in ('entry_seconds', 'agreement', 'expanded', 'move_target_R'):
        np.testing.assert_array_equal(q[key], selected[key])
    winners = q.baseline_result.eq('target').to_numpy()
    half = q.before_stop_mfe_R.to_numpy() >= .5 - EPS
    require(np.all(~winners | half), '1.5R implies 0.5R')
    summary = {}
    for name in ARMS:
        keep = selected['take' if name == 'followthrough' else name].to_numpy(bool)
        n = int(keep.sum())
        t = int(winners[keep].sum())
        out = dict(selected=n, targets=t, stops=int(q.baseline_result[keep].eq('stop').sum()),
                   timeouts=int(q.baseline_result[keep].eq('timeout').sum()),
                   half_hits=int(half[keep].sum()),
                   precision=t / n if n else None, recall=t / int(winners.sum()),
                   denominator=int(winners.sum()), ticks=int(q.ticks_seen[keep].sum()))
        for key, tp in [('baseline', np.full(len(q), 1.5)), ('move', q.move_target_R.to_numpy())]:
            hit = q[key + '_result'].eq('target').to_numpy()
            stopped = q[key + '_result'].eq('stop').to_numpy()
            marks = q.stop_or_final_R.to_numpy()
            nominal = np.where(hit, tp, np.where(stopped, -1., marks))
            stop_quotes = np.where(hit, tp, marks)
            out[key + '_hits'] = int(hit[keep].sum())
            out[key + '_R'] = float(nominal[keep].sum())
            out[key + '_extra_005R'] = out[key + '_R'] - EXTRA_R * n
            out[key + '_stop_quotes_R'] = float(stop_quotes[keep].sum())
        summary[name] = out
    return summary


def run(filename):
    d, m, h = inputs()
    X = context(d, m, h)
    Z = targets.augmented(d, m, X)
    path = targets.replay_bars(d, m)
    np.testing.assert_array_equal(path['outcome'][:, targets.BASE], d.outcome)
    report, frame = evaluate_year(d, X, Z, path, 2026)
    earlier, _ = evaluate_year(d, X, Z, path, 2025)
    report.update(earlier=earlier, quotes=quote_summary(frame, filename),
                  protocol='followthrough.md', source_sha256=DIGEST,
                  quote_recall_pool='Original 1.50R targets among the 46 RF2 picks',
                  candle_recall_pool='Original 1.50R targets among all EMA candidates in each year')
    data = json.dumps(report, indent=2, allow_nan=False)
    frame.to_csv(OUT / 'followthrough.csv', index=False)
    (OUT / 'followthrough.json').write_text(data + '\n', encoding='utf-8')
    print('Reproduced archived selections and move targets in both years.')
    print(json.dumps({k: report[k] for k in ('training','calibration','quotes','candles')}, indent=2))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('quote_csv', nargs='?', type=Path, default=INP/'targets46.csv')
    run(cli.parse_args().quote_csv)
