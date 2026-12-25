"""Paired first and next quote comparisons on the frozen development decisions."""
from math import isfinite

import gate_audit
from development_quotes import EPS
from entry_retest import payoff
from gate_audit import check, np


def _immediate(q):
    return bool(q.spread_points/10/q.risk_pips >= 1-EPS)


def _index(rows, pairs):
    """Keep the decision independent of the subsequent price and both outcomes."""
    sides = dict(zip(rows.entry, rows.sign))
    by_entry = {}
    previous = -1
    for p in pairs:
        a, b = p.first, p.later
        check(previous < a.entry == b.entry and sides.get(a.entry) == a.side == b.side,
              'Unmatched, repeated or unordered quote pair')
        check(0 <= a.delay_ms < b.delay_ms < 30000, 'Invalid paired quote timing')
        for q in (a, b):
            check(all(isfinite(v) for v in (q.risk_pips, q.spread_points, q.gross))
                  and q.risk_pips > 0 and q.spread_points > 0, 'Invalid risk or spread')
            check((q.outcome == 'target' and q.gross == 1.5)
                  or (q.outcome == 'stop' and q.gross <= -1+EPS)
                  or (q.outcome == 'timeout' and -1+EPS < q.gross < 1.5-EPS),
                  'Invalid quote payout')
            if _immediate(q):
                check(q.outcome == 'stop' and abs(q.gross+q.spread_points/10/q.risk_pips) < 1e-8,
                      'Inconsistent immediate stop')
        check(isinstance(p.feasible, (bool, np.bool_)) and p.feasible != _immediate(a),
              'Decision differs from first quote feasibility')
        previous = a.entry
        by_entry[a.entry] = p
    return by_entry


def _median(values):
    return float(np.median(values)) if values else None


def _card(quotes, pool_hits, pool_unknown, unknown, *, variable=False):
    """Observed metrics use checked pairs only. Bounds include all unresolved cases."""
    n = len(quotes)
    hits = sum(q.outcome == 'target' for q in quotes)
    gross = np.array([q.gross for q in quotes], dtype=float)
    risk = np.array([q.risk_pips for q in quotes], dtype=float)
    fixed, pip = payoff(gross-.05), payoff(gross-.5/risk)
    # For a fixed mask, only missing skips can add hits to the denominator
    # without helping the numerator. A missing gate decision can go either way.
    possible_skips = pool_unknown if variable else pool_unknown-unknown
    precision_bounds = ([hits/(n+unknown), (hits+unknown)/(n+unknown)]
                        if n+unknown else None)
    recall_bounds = ([hits/(pool_hits+possible_skips), (hits+unknown)/(pool_hits+unknown)]
                     if pool_hits else None)
    # No finite loss floor. For the half-pip ceiling, omit the charge on
    # unresolved entries since we do not know the distance converting it to R.
    return dict(n=n, hits=hits, stops=sum(q.outcome == 'stop' for q in quotes),
                timeouts=sum(q.outcome == 'timeout' for q in quotes),
                immediate_stops=sum(_immediate(q) for q in quotes),
                precision=hits/n if n else None, recall=hits/pool_hits if pool_hits else None,
                precision_bounds=precision_bounds, recall_bounds=recall_bounds,
                gross_R=float(gross.sum()), net_R=fixed['net_R'], max_dd_R=fixed['max_dd_R'],
                half_pip_R=pip['net_R'], half_pip_max_dd_R=pip['max_dd_R'],
                upper_net_R=fixed['net_R']+1.45*unknown,
                upper_half_pip_R=pip['net_R']+1.5*unknown,
                median_delay_ms=_median([q.delay_ms for q in quotes]),
                median_spread_pips=_median([q.spread_points/10 for q in quotes]),
                median_risk_pips=_median(risk.tolist()))


def _timing(pairs):
    spreads = [(p.later.spread_points-p.first.spread_points)/10 for p in pairs]
    risks = [p.later.risk_pips-p.first.risk_pips for p in pairs]
    return dict(median_gap_ms=_median([p.later.delay_ms-p.first.delay_ms for p in pairs]),
                median_spread_change_pips=_median(spreads),
                median_risk_change_pips=_median(risks),
                spread_wider=sum(1 for x in spreads if x > 0),
                spread_narrower=sum(1 for x in spreads if x < 0),
                risk_changed=sum(1 for x in risks if abs(x) > 1e-7),
                targets_lost=sum(p.first.outcome == 'target' and p.later.outcome != 'target'
                                 for p in pairs),
                targets_gained=sum(p.first.outcome != 'target' and p.later.outcome == 'target'
                                   for p in pairs))


def _period(rows, by_entry):
    def matched(entries):
        return [by_entry[t] for t in entries if t in by_entry]

    pool = matched(rows.entry)
    missing = len(rows)-len(pool)
    first_hits = sum(p.first.outcome == 'target' for p in pool)
    later_hits = sum(p.later.outcome == 'target' for p in pool)

    def selection(entries):
        pairs = matched(entries)
        unknown = len(entries)-len(pairs)
        first = _card([p.first for p in pairs], first_hits, missing, unknown)
        later = _card([p.later for p in pairs], later_hits, missing, unknown)
        gated = _card([p.later for p in pairs if p.feasible], later_hits, missing, unknown,
                      variable=True)
        removed = [p.later for p in pairs if not p.feasible]
        skipped = _card(removed, later_hits, missing, unknown, variable=True)
        skipped['avoided_loss_R'] = float(sum(max(0., .05-q.gross) for q in removed))
        skipped['avoided_half_pip_loss_R'] = float(sum(max(0., .5/q.risk_pips-q.gross)
                                                       for q in removed))
        # Net savings include both avoided losses and forgone gains on the
        # exact same repriced path. A subset can never improve full-pool recall.
        metrics = ('gross_R', 'net_R', 'half_pip_R', 'max_dd_R', 'half_pip_max_dd_R')
        delay = {key: later[key]-first[key] for key in metrics}
        effect = {key: gated[key]-later[key] for key in metrics}
        for key in ('precision', 'recall'):
            effect[key+'_pp'] = (100*(gated[key]-later[key]) if gated[key] is not None else None)
        return dict(eligible=len(entries), checked=len(pairs), unknown=unknown,
                    first=first, later=later, gated=gated, skipped=skipped,
                    gated_minus_later=effect, later_minus_first=delay, timing=_timing(pairs))

    return dict(candidates=len(rows), checked=len(pool), unknown=missing, complete=missing == 0,
                first_pool_targets=first_hits, later_pool_targets=later_hits,
                all=selection(rows.entry),
                **{arm: selection(rows.loc[rows[arm], 'entry']) for arm in gate_audit.ARMS})


def _criteria(period):
    """Annual full-pool rule in feasibility.md. Allow for floating-point summation."""
    if not period['complete']:
        return None
    pool = period['all']
    delta = pool['gated_minus_later']
    return dict(fewer_immediate_stops=pool['gated']['immediate_stops'] < pool['later']['immediate_stops'],
                no_lost_targets=pool['skipped']['hits'] == 0,
                improved_net=delta['net_R'] > EPS,
                improved_half_pip=delta['half_pip_R'] > EPS,
                drawdown_no_worse=delta['max_dd_R'] <= EPS,
                half_pip_drawdown_no_worse=delta['half_pip_max_dd_R'] <= EPS)


def summarize(rows, pairs):
    """Return pooled and annual aggregates. Discard candle outcomes before scoring."""
    gate_audit.validate(rows)
    decisions = rows[['entry', 'sign', 'quarter', *gate_audit.ARMS]]
    by_entry = _index(decisions, pairs)
    annual = {y: _period(frame, by_entry)
              for y, frame in decisions.groupby(decisions.quarter.str[:4])}
    criteria = {y: _criteria(period) for y, period in annual.items()}
    passed = all(c is not None and all(c.values()) for c in criteria.values())
    return dict(pooled=_period(decisions, by_entry), annual=annual, criteria=criteria,
                execution_research_pass=passed,
                scope='Point estimates and changes use checked pairs only. Unknowns enter '
                      'coverage, bounds and ceilings only. Full recall uses the corresponding '
                      'entry timing across all EMA signals. No fees or fills are verified.')
