"""Descriptive logistic gate audit on the frozen 2024–25 annual RF2 decisions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import training_windows as windows
from training_windows import c, check, history, np, pd


ARMS = ('expanding', 'rolling_12')
FLAGS = [*ARMS, *(name+'_rf2' for name in ARMS)]
COSTS = ('no_extra', 'extra_005R', 'extra_half_pip')
# The primary training_windows run, in entry order. Outcomes and risk are
# deliberately separate so a checked quote replay can replace candle estimates.
DECISIONS = '949bf7972f6d9600369d825cb5d255e7d9d3819cef9297ae9a1dc0cad4036196'


def validate(rows):
    identity = ['entry', 'sign', *FLAGS]
    fields = identity + ['quarter', 'outcome', 'r_low', 'r_high', 'risk_pips']
    check(len(rows) == 310 and rows.columns.is_unique and set(fields) <= set(rows.columns)
          and not rows[fields].isna().any().any(), 'Expected 310 complete matched entries')
    check(pd.api.types.is_integer_dtype(rows.entry) and rows.sign.isin([-1, 1]).all()
          and all(rows[k].dtype == bool for k in FLAGS)
          and sha256(rows[identity].to_numpy(dtype='<i8').tobytes()).hexdigest() == DECISIONS,
          'Annual identities or frozen decisions changed')
    quarter = pd.to_datetime(rows.entry, unit='s').dt.to_period('Q').astype(str)
    check(rows.quarter.eq(quarter).all(), 'Incorrect development quarter')
    check(rows.outcome.isin(['target', 'stop', 'timeout', 'ambiguous']).all()
          and np.isfinite(rows[['r_low', 'r_high', 'risk_pips']]).all().all()
          and (rows.risk_pips > 0).all() and (rows.r_low <= rows.r_high).all()
          and rows.outcome.eq('ambiguous').eq(rows.r_low < rows.r_high).all(),
          'Invalid outcomes, return bounds or risk')


def comparison(rows, arm):
    """Measure the gate's effect using the same outcome for each shared entry."""
    rf, kept = rows[arm+'_rf2'], rows[arm]
    check(rf.any() and kept.any() and not (kept & ~rf).any(),
          'Expected nonempty Agreement contained in RF2')
    panel = rows.assign(rf2=rf, agreement=kept, vetoed=rf & ~kept)
    cards = {name: c.card(panel, name) for name in ('rf2', 'agreement', 'vetoed')}
    base, accepted, veto = cards['rf2'], cards['agreement'], cards['vetoed']

    # For retained hits A and vetoed hits V the precision change equals
    # A / kept - (A + V) / RF2. It increases with A and decreases with V.
    def precision(a, v):
        return 100*(a/accepted['selected'] - (a+v)/base['selected'])

    lower = precision(accepted['targets'], veto['targets'] + veto['ambiguous'])
    upper = precision(accepted['targets'] + accepted['ambiguous'], veto['targets'])
    # Full-pool recall and return contributions of retained entries cancel.
    recall = [veto['recall_high'], veto['recall_low']]
    effect = dict(precision_pp=[lower, upper],
                  recall_pp=[-100*x for x in recall] if None not in recall else None,
                  net_R={cost: [-veto[b][cost]['net_R'] for b in ('high', 'low')]
                         for cost in COSTS})
    # At the same entry count, compare against the period's mean RF2 return
    # multiplied by the number kept. Opposite signs require opposite bounds.
    share = accepted['selected']/base['selected']
    same_count = {
        cost: [(1-share)*accepted[a][cost]['net_R'] - share*veto[v][cost]['net_R']
               for a, v in (('low', 'high'), ('high', 'low'))]
        for cost in COSTS
    }
    return dict(rules=cards, agreement_minus_rf2=effect, net_R_above_same_count_rf2=same_count)


def audit(rows):
    """Accept a single complete, aligned source of labels and risk for all 310."""
    validate(rows)

    def period(frame):
        return dict(candidates=len(frame), targets=int(frame.outcome.eq('target').sum()),
                    ambiguous=int(frame.outcome.eq('ambiguous').sum()),
                    **{name: comparison(frame, name) for name in ARMS})

    quarters = {}
    for quarter, frame in rows.groupby('quarter', sort=True):
        quarters[quarter] = {name: comparison(frame, name)['agreement_minus_rf2'] for name in ARMS}
    return dict(pooled=period(rows),
                annual={year: period(frame) for year, frame in rows.groupby(rows.quarter.str[:4])},
                quarterly_effects=quarters)


def candle_rows(manifest=None):
    """Replay just the four annual fits in the existing primary comparison."""
    d, x, labels, _ = history.load(manifest or history.saved_batch(), end=history.DEVELOPMENT_END)
    return annual_rows(d, x, labels)


def annual_rows(d, x, labels):
    """Reuse verified development data without reloading the expanded archive."""
    scores = pd.concat([windows.fold(d, x, labels, year, arm)[0]
                        for year in windows.ANNUAL for arm in ARMS], ignore_index=True)
    rows = windows.matched(d, labels, scores, windows.ANNUAL, ARMS)
    validate(rows)
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, help='Default is the single saved earlier export')
    try:
        report = audit(candle_rows(parser.parse_args().manifest))
        print(json.dumps(dict(source='candles', **report), indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        sys.exit('Gate audit stopped. '+str(exc))
