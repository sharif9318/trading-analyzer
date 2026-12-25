"""Read-only RF2 split audit for the frozen EURUSD study. See investigation.md."""
from fractions import Fraction
import json

import study as s
from study import np
from followthrough import require, split
from recovery import archive


def proxies(a, hits_a, b, hits_b):
    """Weighted negative Gini with separate rounding and with a fused right product."""
    x = 1. - (hits_a**2 + (a-hits_a)**2) / (a*a)
    y = 1. - (hits_b**2 + (b-hits_b)**2) / (b*b)
    left = -a*x
    # Round the exact difference once to simulate the Mac wheel's fused operation
    # on Python 3.12, which has no math.fma. Use Python ints for all counts.
    return left - b*y, float(Fraction(left) - b*Fraction(y))


def best_split(values, weights, hits, fused):
    """One sorted float32 feature, unique in both archived training matrices."""
    total, positives = int(weights.sum()), int(hits.sum())
    # The minimum leaf size counts distinct in-bag observations. Gini and
    # probabilities use bootstrap multiplicity. Keep the first best split.
    a = k = 0
    best, index = -np.inf, None
    for i, (weight, hit) in enumerate(zip(weights, hits), 1):
        a += int(weight)
        k += int(hit)
        if i < 8 or len(values)-i < 8:
            continue
        score = proxies(a, k, total-a, positives-k)[int(fused)]
        if score > best:
            best, index = score, i
    require(index is not None, 'No eligible split')
    return (float(values[index-1]) + float(values[index])) / 2


def feature_draws(random_state):
    """The pinned splitter's xorshift32 and shuffle for two nonconstant features."""
    seed = int(np.random.RandomState(random_state).randint(0, 2**31-1)) or 1
    features = [0, 1]
    while True:
        seed ^= (seed << 13) & 0xffffffff
        seed ^= seed >> 17
        seed ^= (seed << 5) & 0xffffffff
        index = seed % 2
        features[index], features[1] = features[1], features[index]
        yield features[1]


def replay(random_state, samples, x, y, z, fused):
    """Recompute every split and leaf from bootstrap counts and the tree seed."""
    weights = np.bincount(samples, minlength=len(y))
    hits = weights*y
    scores = np.empty(len(z))
    splits = []
    draws = feature_draws(random_state)

    def visit(rows, predict, depth):
        n = int(weights[rows].sum())
        k = int(hits[rows].sum())
        leaf = depth == 2 or len(rows) < 16 or k in (0, n)
        if leaf:
            splits.append(None)
            scores[predict] = k/n
            return
        j = next(draws)
        ordered = rows[np.argsort(x[rows, j])]
        cut = best_split(x[ordered, j], weights[ordered], hits[ordered], fused)
        splits.append((j, cut))
        left = x[rows, j].astype(float) <= cut
        go_left = z[predict, j].astype(float) <= cut
        visit(rows[left], predict[go_left], depth+1)
        visit(rows[~left], predict[~go_left], depth+1)

    visit(np.flatnonzero(weights), np.arange(len(z)), 0)
    return scores, splits


def refit(train_features, labels, features):
    """Only training rows supply outcomes. No archived predictions enter the replay."""
    x = np.asarray(train_features, dtype=np.float32)
    z = np.asarray(features, dtype=np.float32)
    y = np.asarray(labels)
    require(y.ndim == 1 and x.shape == (len(y), 2) and z.ndim == 2 and z.shape[1] == 2
            and np.isfinite(x).all() and np.isfinite(z).all() and set(y) == {0, 1},
            'Invalid RF2 inputs')
    y = y.astype(int)
    ordered = np.sort(x, axis=0)
    require((ordered[1:] > ordered[:-1] + np.float32(1e-7)).all(),
            'Reference replay requires distinct separated feature values')
    model = s.RandomForestClassifier(n_estimators=300, random_state=42, max_depth=2,
                                     min_samples_leaf=8, max_features=1, n_jobs=1).fit(x, y)
    totals = {key: np.zeros(len(z)) for key in ('separate', 'fused')}
    native_matches = {key: True for key in totals}
    changes = []
    for i, (estimator, sample) in enumerate(zip(model.estimators_, model.estimators_samples_), 1):
        tree = estimator.tree_
        native = estimator.predict_proba(z)[:, 1]
        native_cuts = [None if j < 0 else (j, t) for j, t in zip(tree.feature, tree.threshold)]
        cuts = {}
        for key in totals:
            score, cuts[key] = replay(estimator.random_state, sample, x, y, z, fused=key == 'fused')
            totals[key] += score
            native_matches[key] &= np.array_equal(score, native) and native_cuts == cuts[key]
        if cuts['separate'] != cuts['fused']:
            changes.append(dict(tree=i, root=cuts['separate'][0] != cuts['fused'][0]))
    require(any(native_matches.values()), 'Neither arithmetic mode explains the installed forest')
    scores = {key: value/len(model.estimators_) for key, value in totals.items()}
    scores['native'] = model.predict_proba(z)[:, 1]
    return scores, changes, [key for key, same in native_matches.items() if same]


def audit(d, year):
    fit, cal, ev = split(d, year)
    train = fit[d.outcome.iloc[fit].ne('ambiguous').to_numpy()]
    require(d.known_by.iloc[train].max() < d.entry.iloc[cal].min() and
            d.known_by.iloc[cal].max() < d.entry.iloc[ev].min(), 'Overlapping labels')
    z = d[['breakout', 'h1_distance']].to_numpy()
    scores, changes, matches = refit(z[train], d.outcome.iloc[train].eq('target'), z)
    saved = archive(year)
    policy = json.loads((s.OUT/'policies.json').read_text())[str(year)]
    require(np.array_equal(saved.entry, d.entry.iloc[ev]), 'Archived entries changed')
    metrics = {}
    reference = scores['separate'][cal]
    for name, score in scores.items():
        cut = s.threshold(score, cal, 1/3)
        top = s.threshold(score, cal, .1)
        delta = np.abs(score[ev] - saved.RF2_score.to_numpy())
        cohort_diff = (score[cal] >= cut) != (reference >= policy['rf2_cut'])
        top_diff = (score[cal] >= top) != (reference >= policy['rf2_top_decile'])
        metrics[name] = dict(max_abs_error=float(delta.max()), outside_1e_11=int((delta > 1e-11).sum()),
                             cutoff=cut, top_decile=top,
                             calibration_changed=int(cohort_diff.sum()),
                             top_decile_calibration_changed=int(top_diff.sum()),
                             decisions_changed=int(((score[ev] >= cut) != saved.RF2).sum()))
    check = metrics['separate']
    require(check['max_abs_error'] == 0 and check['decisions_changed'] == 0
            and check['cutoff'] == policy['rf2_cut']
            and check['top_decile'] == policy['rf2_top_decile'],
            'Separate arithmetic did not exactly recover the RF2 archive')
    return dict(year=year, training=len(train), calibration=len(cal), evaluation=len(ev),
                native_matches=matches, changed_trees=changes, scores=metrics)


if __name__ == '__main__':
    signals, _, _ = s.inputs()
    print(json.dumps([audit(signals, y) for y in (2025, 2026)], indent=2, allow_nan=False))
