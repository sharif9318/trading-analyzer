"""Compile the original 2026 classifiers and exit forecast into private MQL arrays."""
import hashlib
from pathlib import Path
import re
import tempfile

import study as s
from study import np
import targets
from followthrough import require, split
from recovery import archive
import rf2_parity


TEMPLATE = s.ROOT/'agreement_paper.mq5.in'
NAME = 'EurUsdAgreementPaper'
SHAPE = s.FEATURES + ['same_slot_ticks', 'side', 'hour_from_8', 'signed_body',
                      'range_6', 'atr_relative', 'ema_slope_8h', 'atr_to_risk']


def classification_nodes(x, y):
    """Reconstruct separate-rounding splits, including the archived tree 169."""
    model = s.RandomForestClassifier(n_estimators=300, random_state=42, max_depth=2,
                                     min_samples_leaf=8, max_features=1, n_jobs=1).fit(x, y)
    nodes = []
    for tree, sample in zip(model.estimators_, model.estimators_samples_):
        # Replay on the fit rows. All rows ending in one leaf get its exact
        # bootstrap probability, so no evaluation labels enter the export.
        probabilities, splits = rf2_parity.replay(tree.random_state, sample, x, y, x, False)
        stream = iter(splits)
        root = len(nodes)
        nodes.extend([(-1, 0.)]*7)

        def fill(offset, rows):
            branch = next(stream)
            if branch is None:
                p = probabilities[rows]
                require(len(p) and (p == p[0]).all(), 'Invalid reconstructed leaf')
                nodes[root+offset] = (-1, p[0])
                return
            j, cut = branch
            nodes[root+offset] = (j+1, cut)  # Full features start with spread.
            left = x[rows, j].astype(float) <= cut
            fill(offset*2+1, rows[left])
            fill(offset*2+2, rows[~left])

        fill(0, np.arange(len(y)))
        require(not list(stream), 'Incomplete reconstruction')
    return nodes


def regression_nodes(model):
    nodes = []
    for estimator in model.estimators_:
        tree = estimator.tree_
        root = len(nodes)
        nodes.extend([(-1, 0.)]*15)

        def fill(offset, index):
            if tree.children_left[index] < 0:
                nodes[root+offset] = (-1, tree.value[index, 0, 0])
                return
            nodes[root+offset] = (int(tree.feature[index]), tree.threshold[index])
            fill(offset*2+1, tree.children_left[index])
            fill(offset*2+2, tree.children_right[index])

        fill(0, 0)
    return nodes


def forest(nodes, width, z):
    """Test the exported layout independently of the training implementation."""
    x = np.asarray(z, dtype=np.float32).astype(float)
    cols = np.array([f for f, v in nodes])
    values = np.array([v for f, v in nodes])
    require(len(nodes) == width*300, 'Forest size changed')
    scores = np.zeros(len(x))
    for start in range(0, len(nodes), width):
        pos = np.full(len(x), start)
        for _ in range(2 if width == 7 else 3):
            col = cols[pos]
            right = x[np.arange(len(x)), col] > values[pos]
            pos = np.where(col < 0, pos, start+2*(pos-start)+1+right)
        require((cols[pos] == -1).all(), 'Invalid tree layout')
        scores += values[pos]
    return scores/300.


def parameters():
    d, m, h = s.inputs()
    fit, cal, ev = split(d, 2026)
    require(d.known_by.iloc[fit].max() < d.entry.iloc[cal].min() and
            d.known_by.iloc[cal].max() < d.entry.iloc[ev].min(), 'Overlapping outcomes')
    train = fit[d.outcome.iloc[fit].ne('ambiguous').to_numpy()]
    y = d.outcome.iloc[train].eq('target').to_numpy(dtype=int)
    z = targets.augmented(d, m, s.context(d, m, h))
    require(list(z.columns) == SHAPE and np.isfinite(z.to_numpy()).all(), 'Feature order changed')
    clf = classification_nodes(z.iloc[train, 1:3].to_numpy(dtype=np.float32), y)
    rf = forest(clf, 7, z)
    lr = s.make_pipeline(s.StandardScaler(), s.LogisticRegression(C=.1, max_iter=1000))
    x = z[s.FEATURES].to_numpy()
    lr.fit(x[train], y)
    logistic = lr.predict_proba(x)[:, 1]
    cuts = [s.threshold(score, cal, 1/3) for score in (rf, logistic)]
    moves = targets.replay_bars(d.iloc[fit], m)['mfe_low'].clip(max=4.)
    reg = targets.RandomForestRegressor(n_estimators=300, random_state=42, max_depth=3,
                                        min_samples_leaf=12, max_features='sqrt', n_jobs=1)
    reg.fit(z.iloc[fit], moves)
    trees = regression_nodes(reg)
    predicted = forest(trees, 15, z)
    ref = float(np.median(predicted[cal]))
    require(ref > 0, 'Missing move reference')
    scaled = 1.5*predicted[ev]/ref
    tp = targets.LEVELS[np.abs(scaled[:, None]-targets.LEVELS).argmin(axis=1)]
    saved = archive(2026)
    require(np.array_equal(saved.entry, d.entry.iloc[ev]) and
            np.array_equal(saved.RF2_score, rf[ev]) and
            np.allclose(saved.logistic_score, logistic[ev], rtol=0, atol=1e-11) and
            np.array_equal(saved.RF2, rf[ev] >= cuts[0]) and
            np.array_equal(saved.agreement, (rf[ev] >= cuts[0]) & (logistic[ev] >= cuts[1])) and
            np.allclose(saved.predicted_capped_mfe_R, predicted[ev], rtol=0, atol=1e-12) and
            np.array_equal(saved.move_scaled_tp_R, tp), 'Model export differs from archive')
    nodes = clf+trees
    return dict(Features=[f for f, _ in nodes], Values=[v for _, v in nodes],
                Center=lr[0].mean_, Scale=lr[0].scale_, Slope=lr[1].coef_[0],
                Policy=[*cuts, float(lr[1].intercept_[0]), ref])


def build():
    lines = []
    for key, values in parameters().items():
        kind = 'int' if key == 'Features' else 'double'
        lines.append(f'const {kind} {key}[{len(values)}]={{')
        data = [format(n, '.17g') for n in values]
        lines.append(',\n'.join('  '+','.join(data[i:i+8]) for i in range(0, len(data), 8)))
        lines.append('};')
    template = TEMPLATE.read_text(encoding='ascii')
    require(template.count('// MODEL DATA') == 1, 'Invalid indicator template')
    full = template.replace('// MODEL DATA', '\n'.join(lines))
    require(not re.search(r'OrderSend|CTrade|MqlTrade|#import|#include|WebRequest|Socket|'
                          r'ChartSet|ExpertRemove|FileDelete|ACCOUNT_LOGIN|SendNotification', full),
            'Unexpected indicator capabilities')
    version = hashlib.sha256(full.encode('ascii')).hexdigest()[:16]
    return full.replace('@BUILD@', version).encode('ascii')


if __name__ == '__main__':
    source = build()
    private = s.ROOT.parent/'private'
    require(not private.is_symlink(), 'Expected local private folder')
    private.mkdir(mode=0o700, exist_ok=True)
    dest = Path(tempfile.mkdtemp(dir=private, prefix='agreement-build-'))/(NAME+'.mq5')
    with dest.open('xb') as f:
        f.write(source)
    print('Matched 153 archived scores, selections and exit targets.')
    print(dest.relative_to(s.ROOT.parent.parent))
