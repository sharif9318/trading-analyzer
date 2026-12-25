"""Quarterly development screen using 2023–25 only. See investigation.md."""
import argparse
import json
from pathlib import Path
import tempfile

import study as s
from study import np, pd
import breakout_features
import recovery
import rf2_parity
import targets
from rejected_only import partition, seconds, require


QUARTERS = pd.period_range('2024Q1', '2025Q4', freq='Q')
ARMS = ('control', 'augmented')


def development_data():
    d, m, h = s.inputs()
    stop = (QUARTERS[-1]+1).start_time
    d = d.loc[d.entry < seconds(QUARTERS[-1]+1)].copy()
    m, h = m.loc[m.time < stop], h.loc[h.time < stop]
    require(len(d) == 457 and (d.i+20 <= len(m)).all(), 'Unexpected development sample')
    original = s.predictors(d, m, s.precompute(m))
    extra = breakout_features.panel(d[['entry', 'sign', 'boundary']], m, h)
    return d, original.join(extra, validate='one_to_one'), m


def fold(d, features, quarter):
    """Score a complete quarter without consulting its outcomes."""
    require(quarter in QUARTERS, 'Outside the development period')
    start, end = seconds(quarter), seconds(quarter+1)
    fit, cal = partition(d, seconds(quarter-1), start)
    test = np.flatnonzero((d.entry >= start) & (d.entry < end))
    require(len(test) and features.index.equals(d.index) and d.index.equals(pd.RangeIndex(len(d)))
            and d.entry.is_unique and d.entry.is_monotonic_increasing, 'Invalid candidate order')
    x = features.iloc[:test[-1]+1]
    y = d.outcome.iloc[fit].eq('target').astype(int)
    z = x[['breakout', 'h1_distance']].to_numpy()
    scores, _, _ = rf2_parity.refit(z[fit], y, z)
    rf = scores['separate']
    rf_cut = s.threshold(rf, cal, 1/3)
    use = np.r_[cal, test]
    other = scores['fused']
    require(np.array_equal(rf[use] >= rf_cut, other[use] >= s.threshold(other, cal, 1/3)),
            'RF2 arithmetic changes the calibration or evaluation cohort')
    rejects = cal[rf[cal] < rf_cut]
    require(len(rejects), 'Empty calibration rejection pool')
    frame = d.iloc[test][['entry', 'direction']].copy()
    frame['quarter'] = str(quarter)
    frame['rf_score'], frame['rf_cut'] = rf[test], rf_cut
    frame['rf2'] = rf[test] >= rf_cut
    frame['fit_n'], frame['cal_n'], frame['cal_rejects'] = len(fit), len(cal), len(rejects)
    for name in ARMS:
        columns = s.FEATURES if name == 'control' else s.FEATURES + breakout_features.FEATURES
        model = s.make_pipeline(s.StandardScaler(), s.LogisticRegression(C=.1, max_iter=1000))
        model.fit(x.iloc[fit][columns], y)
        score = model.predict_proba(x[columns])[:, 1]
        if name == 'control':
            frame['logistic_cut'] = s.threshold(score, cal, 1/3)
            frame['agreement'] = frame.rf2 & (score[test] >= frame.logistic_cut)
        cut = s.threshold(score, rejects, .1)
        add, combined = recovery.select(frame.rf2, frame.agreement, score[test], cut)
        frame[name+'_score'], frame[name+'_cut'] = score[test], cut
        frame[name+'_add'], frame[name] = add, combined
    return frame


def rank_rejects(frame):
    """Estimate AUC from pairs within the same quarter, excluding unknown order."""
    rejects = frame.loc[~frame.rf2]
    clear = rejects.loc[rejects.outcome != 'ambiguous']
    credit = dict.fromkeys(ARMS, 0.)
    pairs = quarters = 0
    for _, group in clear.groupby('quarter'):
        positive = group.outcome.eq('target').to_numpy()
        n = int(positive.sum() * (~positive).sum())
        pairs += n
        quarters += int(n > 0)
        for key in ARMS:
            values = group[key+'_score'].to_numpy()
            delta = values[positive, None] - values[~positive]
            credit[key] += float((delta > 0).sum() + .5*(delta == 0).sum())
    require(pairs, 'No within-quarter winner/negative pairs')
    return dict(rejected=len(rejects), ambiguous=len(rejects)-len(clear),
                pairs=pairs, contributing_quarters=quarters,
                auc={name: val/pairs for name, val in credit.items()})


def card(frame, name):
    keep = frame[name].to_numpy()
    stats = s.counts(frame.outcome.to_numpy(), keep)
    for bound in ('low', 'high'):
        stats[bound] = recovery.payoff(frame.loc[keep, 'r_'+bound].to_numpy())
    return stats


def summarize(frame):
    require(frame.outcome.isin(['target', 'stop', 'timeout', 'ambiguous']).all()
            and frame.outcome.eq('target').any(), 'Invalid or undefined target pool')
    rank = rank_rejects(frame)
    cards = {name: card(frame, name) for name in (
        'agreement', 'control_add', 'control', 'augmented_add', 'augmented')}
    base, add, combined = (cards[k] for k in ('agreement', 'augmented_add', 'augmented'))
    require(base['selected'], 'Undefined comparator')
    # For nested decisions, worst precision change occurs with every ambiguous
    # Agreement case a hit and all ambiguous additions misses. Recall improves
    # under every assignment iff at least one addition is a clear hit.
    criteria = dict(precision=add['selected'] > 0 and add['precision_low'] > base['precision_high'],
                    recall=add['targets'] > 0, enough=add['selected'] >= recovery.MIN_ADDITIONS,
                    positive_additions=add['low']['net_R'] > 0,
                    positive_union=combined['low']['net_R'] > 0,
                    ranking=rank['auc']['augmented'] > rank['auc']['control'])
    return dict(candidates=len(frame), clear_hits=int(frame.outcome.eq('target').sum()),
                ambiguous=int(frame.outcome.eq('ambiguous').sum()), extra_R=recovery.EXTRA_R,
                rank=rank, cards=cards, criteria=criteria, advance=all(criteria.values()))


def run():
    d, features, m = development_data()
    decisions = pd.concat([fold(d, features, q) for q in QUARTERS], verify_integrity=True)
    expected = d.loc[d.entry >= seconds(QUARTERS[0])]
    require(decisions.entry.equals(expected.entry), 'Missing or misaligned decisions')
    # Attach candle outcomes only after the decisions are complete.
    replay = targets.replay_bars(expected, m)
    require(np.array_equal(replay['outcome'][:, targets.BASE], expected.outcome),
            'Candle labels differ from the audit')
    for bound in ('low', 'high'):
        require(np.array_equal(replay[bound][:, targets.BASE], expected['r_'+bound]),
                'Candle returns differ from the audit')
    frame = decisions.assign(outcome=expected.outcome, r_low=replay['low'][:, targets.BASE],
                             r_high=replay['high'][:, targets.BASE])
    return summarize(frame), frame


def save(summary, frame):
    private = s.ROOT.parent/'private'
    require(not private.is_symlink(), 'Use a local private output directory')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='feature-screen-', dir=private))
    frame.to_csv(folder/'decisions.csv', index=False)
    (folder/'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    return folder


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--save', action='store_true', help='Retain a private copy of all scores')
    args = cli.parse_args()
    summary, ledger = run()
    print(json.dumps(summary, indent=2, allow_nan=False))
    if args.save:
        print('Saved', save(summary, ledger).relative_to(s.ROOT.parent.parent))
