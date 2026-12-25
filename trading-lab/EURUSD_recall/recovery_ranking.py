"""Threshold-free ranking of the RF2 rejects. No fitting or selection."""
from study import np, pd


def _rejects(frame, candles=False):
    fields = ['rf2', 'original', 'recovery_score', 'month']
    if (not isinstance(frame, pd.DataFrame) or not frame.columns.is_unique
            or not set(fields).issubset(frame) or frame[fields].isna().any().any()):
        raise ValueError('Missing or duplicate ranking inputs')
    labels = ['target', 'stop', 'timeout'] + (['ambiguous'] if candles else [])
    if not frame.original.isin(labels).all() or not pd.api.types.is_bool_dtype(frame.rf2):
        raise ValueError('Invalid outcome or RF2 flag')
    if frame.recovery_score.dtype.kind not in 'fiu' or not frame.recovery_score.between(0, 1).all():
        raise ValueError('Expected finite probability scores')
    if frame.rf2.all() or frame.month.astype(str).str.strip().eq('').any():
        raise ValueError('Missing RF2 rejects or month labels')
    return frame.loc[~frame.rf2]


def _metrics(pos, neg):
    """Rows are samples and columns are tied score groups, highest first."""
    wins, losses = pos.sum(axis=1), neg.sum(axis=1)
    below = losses[:, None] - neg.cumsum(axis=1)
    pairs = (pos * (below + 0.5 * neg)).sum(axis=1)
    # Empty leading groups in a resample have zero contribution to AP.
    precision = pos.cumsum(axis=1) / np.maximum(1, (pos + neg).cumsum(axis=1))
    with np.errstate(invalid='ignore'):
        auc = pairs / (wins * losses)
        ap = (pos * precision).sum(axis=1) / wins
        prevalence = wins / (wins + losses)
    return auc, ap, ap - prevalence


def _interval(values):
    valid = values[np.isfinite(values)]
    bounds = np.percentile(valid, [2.5, 97.5]).tolist() if len(valid) else [None, None]
    return dict(percentiles=bounds, undefined=len(values) - len(valid))


def ranking(frame):
    """Resample all calendar blocks, even months with no RF2 rejects."""
    rows = _rejects(frame)
    months, ids = np.unique(frame.month.to_numpy(), return_inverse=True)
    month = ids[~frame.rf2.to_numpy(dtype=bool)]
    levels, group = np.unique(-rows.recovery_score.to_numpy(dtype=float), return_inverse=True)
    pos = np.zeros((len(months), len(levels)), dtype=np.int64)
    neg = np.zeros_like(pos)
    hit = rows.original.eq('target').to_numpy(dtype=bool)
    np.add.at(pos, (month, group), hit)
    np.add.at(neg, (month, group), ~hit)

    # The first row counts each month once for the point estimate.
    draws = np.random.default_rng(20261225).integers(len(months), size=(10000, len(months)))
    weights = np.zeros((len(draws) + 1, len(months)), dtype=np.int64)
    weights[0] = 1
    np.add.at(weights, (np.arange(1, len(weights))[:, None], draws), 1)
    auc, ap, lift = _metrics(weights @ pos, weights @ neg)
    intervals = dict(auc=_interval(auc[1:]), average_precision=_interval(ap[1:]),
                     ap_minus_prevalence=_interval(lift[1:]))
    return dict(n=len(rows), hits=int(hit.sum()), prevalence=float(hit.mean()),
                auc=float(auc[0]) if np.isfinite(auc[0]) else None,
                average_precision=float(ap[0]) if np.isfinite(ap[0]) else None,
                intervals=intervals)


def candle_ranking(frame):
    """Exact AUC extremes over all ambiguous label assignments with both classes."""
    rows = _rejects(frame, candles=True)
    ambiguous = rows.original.eq('ambiguous')
    hit = rows.original.eq('target')

    def auc(rank_sum, wins, n):
        return (rank_sum - wins * (wins + 1) / 2) / (wins * (n - wins))

    clear = rows.loc[~ambiguous]
    wins = int(hit.sum())
    clear_auc = None
    if 0 < wins < len(clear):
        clear_sum = clear.recovery_score.rank(method='average')[clear.original.eq('target')].sum()
        clear_auc = float(auc(clear_sum, wins, len(clear)))

    # At fixed winner count AUC is increasing in the sum of winning midranks.
    ranks = rows.recovery_score.rank(method='average')
    unknown = np.sort(ranks[ambiguous].to_numpy(dtype=float))
    counts = wins + np.arange(len(unknown) + 1)
    valid = (counts > 0) & (counts < len(rows))
    bounds = [None, None]
    if valid.any():
        base = ranks[hit].sum()
        low = base + np.r_[0., unknown.cumsum()]
        high = base + np.r_[0., unknown[::-1].cumsum()]
        bounds = [float(auc(low[valid], counts[valid], len(rows)).min()),
                  float(auc(high[valid], counts[valid], len(rows)).max())]
    return dict(n=len(rows), ambiguous=len(unknown), clear_n=len(clear),
                clear_auc=clear_auc, auc_bounds=bounds)
