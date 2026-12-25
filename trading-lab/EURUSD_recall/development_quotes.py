"""Validate the read-only 310-case MT5 exports before joining frozen decisions."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys

from build_development import HEADER, NAME, SERVER, require, universe
from earlier_history import FILES, np, pd
import gate_audit


FAILED = {'history_unavailable', 'first_quote_late', 'bid_bar_mismatch', 'interrupted',
          'invalid_quote', 'unordered_or_tied_quote'}
FIELDS = HEADER.split(',')
EPS = 1e-10


@dataclass(frozen=True)
class Quote:
    entry: int
    side: int
    delay_ms: int
    spread_points: int
    risk_pips: float
    outcome: str
    gross: float


def validate(v, case):
    """Validate a summary independently of RF2 or logistic selection."""
    return validate_trace(v, case, study=NAME, opening=True)


def validate_trace(v, case, *, study, opening, failed=FAILED):
    """Share the trace checks. Only the original first bid must equal bar open."""
    def integer(key):
        require(re.fullmatch(r'-?[0-9]{1,16}', v[key]), 'Invalid integer in '+key)
        return int(v[key])

    def number(key, places):
        require(re.fullmatch(r'-?[0-9]{1,12}\.[0-9]{'+str(places)+'}', v[key]),
                'Invalid decimal in '+key)
        return float(v[key])

    require(integer('entry_seconds') == case.entry and integer('side') == case.side
            and v['target_R'] == '1.50' and v['server'] == SERVER and v['symbol'] == 'EURUSD'
            and v['study'] == study, 'Wrong signal, target or broker identity')
    bars, error, ticks = map(integer, ('bars_attempted', 'history_error', 'ticks_seen'))
    require(1 <= bars <= 20 and 0 <= ticks <= 200000*bars and error >= 0, 'Invalid coverage')
    if v['status'] != 'checked':
        require(v['status'] in failed and all(v[k] == '' for k in FIELDS[7:16]),
                'Unexpected failure status or priced failed case')
        return None
    require(bars == 20 and error == 0 and ticks >= 20, 'Incomplete history marked checked')
    start = case.entry*1000
    end = start+18000000
    entry, stop, trigger = map(integer, ('entry_ms', 'stop_ms', 'baseline_trigger_ms'))
    require(start <= entry < start+30000 and (not stop or entry <= stop < end),
            'Late entry or invalid stop time')
    bid, ask = number('bid', 5), number('ask', 5)
    first, high, low, _ = case.ohlc[0]
    require(ask > bid > 0 and (bid == first/100000 if opening else low/100000 <= bid <= high/100000),
            'Wrong opening quote' if opening else 'Invalid later quote')
    price = ask if case.side == 1 else bid
    risk = max(.75*case.atr, case.side*(price-case.boundary))
    require(risk > 0 and abs(number('risk_pips', 10)-risk*10000) < 1e-7, 'Wrong initial risk')
    peak = number('before_stop_mfe_R', 14)
    mark = number('stop_or_final_R', 14)
    require(peak >= 0 and mark <= peak+1e-9 and bool(stop) == (mark <= -1+EPS),
            'Invalid stop, mark or excursion')
    first_r = (bid-ask)/risk
    require((first_r <= -1+EPS) == (stop == entry) and
            (stop != entry or (peak == 0 and abs(mark-first_r) < 1e-8)),
            'Inconsistent first quote stop')
    outcome = 'target' if peak >= 1.5-EPS else 'stop' if stop else 'timeout'
    require(outcome == v['baseline_result'], 'Inconsistent fixed outcome')
    if outcome == 'target':
        require(entry < trigger < (stop or end), 'Invalid target ordering')
    else:
        require(trigger == stop, 'Wrong stop or timeout trigger')
    # The final exit quote is either the first stop or the last quote of bar 20.
    # A target may have been reached earlier. Never debit a later stop in that case.
    final = (stop-start)//900000 if stop else 19
    _, high, low, close = case.ohlc[final]
    units = (price + case.side*risk*mark)*100000
    require(abs(units-round(units)) < 1e-5, 'Off-grid stop or final mark')
    if case.side == 1:
        require(low <= round(units) <= high and (stop or round(units) == close),
                'Long mark inconsistent with bid bar')
    else:
        require(round(units) > (low if stop else close), 'Short mark inconsistent with ask')
    return Quote(case.entry, case.side, entry-start, round((ask-bid)*1e5), risk*10000,
                 outcome, 1.5 if outcome == 'target' else mark)


def checked_batches(paths, cases, header, validator):
    """Validate rows and deduplicate entire checked records before scoring."""
    fields = header.split(',')
    checked, raw, failures = {}, {}, {}
    require(len(paths) <= 620, 'Too many batches')
    for path in paths:
        require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= 256*1024,
                'Expected a bounded local CSV')
        content = path.read_bytes()
        require(content.isascii() and content.endswith(b'\n') and b'\0' not in content,
                'Invalid encoding or incomplete export')
        lines = content.decode('ascii').splitlines()
        require(2 <= len(lines) <= len(cases)+1 and lines[0] == header,
                'Expected the specified study header and at least one row')
        seen = set()
        for line in lines[1:]:
            parts = line.split(',')
            require(len(parts) == len(fields) and re.fullmatch(r'[1-9][0-9]{0,2}', parts[0]),
                    'Malformed case record')
            key = int(parts[0])
            require(key <= len(cases) and key not in seen, 'Repeated or out-of-range case ID')
            seen.add(key)
            record = dict(zip(fields, parts))
            quote = validator(record, cases[key-1])
            if quote is None:
                failures.setdefault(key, set()).add(record['status'])
            else:
                require(key not in raw or raw[key] == line, 'Conflicting checked summaries')
                checked[key], raw[key] = quote, line
    missing = sorted(set(range(1, len(cases)+1)) - set(checked))
    retry = []
    for key in missing:
        if retry and key == retry[-1]['LastCase']+1:
            retry[-1]['LastCase'] = key
        else:
            retry.append(dict(FirstCase=key, LastCase=key))
    coverage = dict(requested=len(cases), batches=len(paths), checked=len(checked),
                    unknown=len(missing), missing_without_attempt=len(set(missing)-set(failures)),
                    failed_unresolved=len(set(failures)-set(checked)),
                    failed_then_checked=len(set(failures) & set(checked)),
                    unresolved_reasons=dict(Counter(reason for i in missing for reason in failures.get(i, ()))),
                    retry_ranges=retry)
    return coverage, checked, raw


def read_batches(paths, cases):
    coverage, checked, _ = checked_batches(paths, cases, HEADER, validate)
    targets = sum(q.outcome == 'target' for q in checked.values())
    coverage['target_count_bounds'] = [targets, targets+coverage['unknown']]
    return coverage, [checked[i] for i in sorted(checked)]


def matched(rows, quotes):
    """Only complete, correctly ordered evidence may replace candle outcomes."""
    gate_audit.validate(rows)
    require(len(quotes) == len(rows)
            and np.array_equal(rows.entry, [q.entry for q in quotes])
            and np.array_equal(rows.sign, [q.side for q in quotes]), 'Incomplete or unmatched quotes')
    gross = [q.gross for q in quotes]
    return rows.assign(outcome=[q.outcome for q in quotes], r_low=gross, r_high=gross,
                       risk_pips=[q.risk_pips for q in quotes])


def describe(cases, quotes):
    def quantiles(values):
        return dict(median=float(np.median(values)), p95=float(np.quantile(values, .95)),
                    maximum=float(max(values))) if values else None

    deltas = [q.spread_points-s.spread_points for s, q in zip(cases, quotes)]
    overshoot = [max(0., -1-q.gross) for q in quotes if q.outcome == 'stop']
    transitions = Counter(s.candle+'_to_'+q.outcome for s, q in zip(cases, quotes))
    return dict(outcomes=dict(Counter(q.outcome for q in quotes)),
                candle_to_quote=dict(transitions),
                first_quote_delay_ms=quantiles([q.delay_ms for q in quotes]),
                exact_nominal_entry_ms=sum(q.delay_ms == 0 for q in quotes),
                spread_pips=quantiles([q.spread_points/10 for q in quotes]),
                wider_than_entry_bar=sum(n > 0 for n in deltas),
                narrower_than_entry_bar=sum(n < 0 for n in deltas),
                risk_changed=sum(abs(q.risk_pips-s.initial_risk*1e4) > 1e-7
                                 for s, q in zip(cases, quotes)),
                total_stop_overshoot_R=sum(overshoot), stop_overshoot_R=quantiles(overshoot))


def coverage_bounds(rows, quotes):
    """Bound the frozen masks without assigning outcomes or risk to missing entries."""
    gate_audit.validate(rows)
    # Only use identities and selection flags. Never fall back to a candle outcome.
    d = rows[['entry', 'sign', 'quarter', *gate_audit.FLAGS]].reset_index(drop=True)
    ids = pd.Index(d.entry).get_indexer([q.entry for q in quotes])
    require(len(ids) > 0 and (ids >= 0).all() and (np.diff(ids) > 0).all()
            and np.array_equal(d.sign.iloc[ids], [q.side for q in quotes]),
            'Unmatched or duplicate partial quotes')
    known = np.zeros(len(d), dtype=bool)
    known[ids] = True
    targets = np.zeros(len(d), dtype=bool)
    targets[ids] = [q.outcome == 'target' for q in quotes]
    gross = np.array([q.gross for q in quotes])
    risk = np.array([q.risk_pips for q in quotes])
    # For a lower bound on maximum drawdown, use the upper bound on each
    # increment. A worse return cannot reduce losses on intervals containing it.
    best = np.full(len(d), 1.5)
    best[ids] = gross

    def period(mask):
        total = int((targets & mask).sum())
        unknown = int((mask & ~known).sum())
        bounds = {}
        for key in gate_audit.FLAGS:
            take = mask & d[key].to_numpy()
            n = int(take.sum())
            missing = int((take & ~known).sum())
            hits = int((take & targets).sum())
            possible = hits+missing
            # For minimum recall only unknown skips hit. For maximum recall
            # only unknown selections hit. Precision always divides by n.
            recall = [hits/(total+unknown-missing), possible/(total+missing)] if total else None
            selected = take[ids]
            # The upper limit is 1.5R per unknown. No finite loss floor is
            # assumed. An unknown risk cannot be used to convert a pip charge.
            ceiling = float(gross[selected].sum()+1.5*missing)
            path = np.r_[0., (best[take]-.05).cumsum()]
            bounds[key] = dict(selected=n, unknown_selected=missing, targets=[hits, possible],
                               precision=[hits/n, possible/n] if n else None, recall=recall,
                               min_drawdown_005R=float((np.maximum.accumulate(path)-path).max()),
                               net_R_upper=dict(no_extra=ceiling, extra_005R=ceiling-.05*n,
                                                extra_half_pip=ceiling-float((.5/risk[selected]).sum())))
        return dict(candidates=int(mask.sum()), pool_targets=[total, total+unknown], rules=bounds)

    return dict(pooled=period(np.ones(len(d), dtype=bool)),
                annual={y: period(d.quarter.str.startswith(y).to_numpy()) for y in ('2024', '2025')},
                limits='Missing quotes remain unknown. Returns are upper bounds. '
                       'The half-pip ceiling charges only selections with checked risk.')


def run(paths, manifest=None, *, bounds=False):
    cases = universe()
    coverage, quotes = read_batches(paths, cases)
    result = dict(source=NAME, coverage=coverage, quotes=None, gate_audit=None,
                  cost_basis='Spread and observed stop overshoot, then 0.05R or 0.50 pip extra. '
                             'No actual fills, commissions or latency verified.')
    if coverage['unknown'] and bounds and quotes:
        by_entry = {s.entry: s for s in cases}
        result['checked_only'] = describe([by_entry[q.entry] for q in quotes], quotes)
        result['coverage_bounds'] = coverage_bounds(gate_audit.candle_rows(manifest), quotes)
    elif not coverage['unknown']:
        candles = gate_audit.candle_rows(manifest)
        frame = matched(candles, quotes)
        result.update(quotes=describe(cases, quotes), gate_audit=gate_audit.audit(frame))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--mt5', action='store_true', help='Read completed local CSVs only')
    source.add_argument('--files', type=Path, nargs='+', help='Supply one or more local CSVs')
    parser.add_argument('--manifest', type=Path, help='Optional saved history manifest for model replay')
    parser.add_argument('--bounds', action='store_true',
                        help='Include coverage bounds and checked-only diagnostics on partial exports')
    args = parser.parse_args()
    try:
        files = sorted(FILES.glob(NAME+'_*.csv')) if args.mt5 else args.files
        report = run(files, args.manifest, bounds=args.bounds)
        print(json.dumps(report, indent=2, allow_nan=False))
        if report['coverage']['unknown']:
            if args.mt5 and not files:
                sys.exit('No export found. Verify the separate chart says EURUSD,M15 and check Experts.')
            sys.exit('Incomplete development coverage. No quote scorecard produced.')
    except (ValueError, OSError) as exc:
        sys.exit('Development quote audit stopped. '+str(exc))
