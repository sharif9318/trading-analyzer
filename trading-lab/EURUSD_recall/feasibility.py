"""Audit first-quote feasibility and next-quote returns on the 310 development entries."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import tempfile

from build_feasibility import FIRST, HEADER, NAME, NEXT, base, require
import development_quotes as dev
from feasibility_metrics import summarize
import gate_audit


@dataclass(frozen=True)
class Pair:
    first: dev.Quote
    later: dev.Quote
    feasible: bool


def validate(record, case):
    require(record['signal_seconds'] == str(case.entry-900), 'Wrong M15 signal bar')
    first = dev.validate_trace(record, case, study=NAME, opening=True,
                               failed=dev.FAILED | {'next_quote_late'})
    if first is None:
        require(all(record[k] == '' for k in NEXT), 'Priced failed next quote')
        return None
    # Decide before reading any next-quote prices or their outcome.
    feasible = first.spread_points/10/first.risk_pips < 1-dev.EPS
    other = {**record, **{k: record['next_'+k] for k in FIRST}}
    later = dev.validate_trace(other, case, study=NAME, opening=False)
    require(int(record['ticks_seen']) >= 21 and first.delay_ms < later.delay_ms,
            'Missing or unordered next quote')

    # On a shared tick stream no first-trace event can occur between the
    # two quotes. Validate the original position at the second tick too.
    price_key, exit_key = ('ask', 'bid') if case.side == 1 else ('bid', 'ask')
    t = int(other['entry_ms'])
    trigger = int(record['baseline_trigger_ms'])
    stop = int(record['stop_ms'])
    if feasible:
        r = case.side*(float(other[exit_key])-float(record[price_key]))*1e4/first.risk_pips
        require((not trigger or trigger >= t)
                and (stop == t) == (r <= -1+dev.EPS)
                and (trigger == t) == (r <= -1+dev.EPS or r >= 1.5-dev.EPS)
                and float(record['before_stop_mfe_R']) >= r-1e-8,
                'Opening trace contradicts next quote')
        if stop == t:
            require(abs(float(record['stop_or_final_R'])-r) < 1e-8
                    and float(record['before_stop_mfe_R']) == 0, 'Wrong second-tick stop')
        if record[price_key] == other[price_key]:
            # The first tick leaves peak at zero. With the same entry price
            # both open traces must be identical from the second tick on.
            require(all(record[k] == other[k] for k in FIRST[4:]),
                    'Identical entry prices produced inconsistent paths')

    def mark(v, q):
        return float(v[price_key])+case.side*q.risk_pips*float(v['stop_or_final_R'])/1e4

    if stop == int(other['stop_ms']):
        # Equal stop timestamps or both traces still open at the deadline.
        require(abs(mark(record, first)-mark(other, later)) < 1e-10, 'Different shared exit quotes')
    return Pair(first, later, feasible)


def read_batches(paths, cases, references):
    coverage, pairs, raw = dev.checked_batches(paths, cases, HEADER, validate)
    _, _, original = dev.checked_batches(references, cases, dev.HEADER, dev.validate)
    shared = original.keys() & pairs.keys()
    for key in shared:
        # The first 20 columns reproduce the original study apart from its name.
        old = original[key].split(',')[:-1]
        require(raw[key].split(',')[:len(old)] == old, 'Development310 first trace changed')
    coverage.update(reference_checked=len(original), matched_first_traces=len(shared))
    return coverage, [pairs[i] for i in sorted(pairs)]


def run(paths, references, manifest=None):
    cases = base.universe()
    coverage, pairs = read_batches(paths, cases, references)
    report = dict(protocol='feasibility.md', coverage=coverage)
    if not pairs:
        return report, None
    rows = gate_audit.candle_rows(manifest)
    require(list(zip(rows.entry, rows.sign)) == [(s.entry, s.side) for s in cases],
            'Reader and annual decisions differ')
    report.update(summarize(rows, pairs))
    if not coverage['matched_first_traces']:
        report['execution_research_pass'] = False
        report['reference_warning'] = 'No shared checked Development310 traces to verify.'
    ledger = rows[['entry', 'sign', 'quarter', *gate_audit.FLAGS]].copy()
    ledger.insert(0, 'case_id', range(1, len(ledger)+1))
    ledger['signal_seconds'] = ledger.entry-900
    checked = {p.first.entry: p for p in pairs}
    ledger['checked'] = ledger.entry.isin(checked)
    ledger['feasible'] = ledger.entry.map({k: p.feasible for k, p in checked.items()})
    for timing in ('first', 'later'):
        for field in ('delay_ms', 'risk_pips', 'spread_points', 'outcome', 'gross'):
            ledger[timing+'_'+field] = ledger.entry.map({
                k: getattr(getattr(p, timing), field) for k, p in checked.items()})
    return report, ledger


def save(report, ledger):
    private = base.ROOT.parent/'private'
    require(not private.is_symlink(), 'Expected a private local folder')
    private.mkdir(mode=0o700, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=private, prefix='feasibility-'))
    ledger.to_csv(folder/'pairs.csv', index=False)
    (folder/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    return folder


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--mt5', action='store_true', help='Read both existing local export sets')
    source.add_argument('--files', type=Path, nargs='+', help='Paired Feasibility310 files')
    parser.add_argument('--reference', type=Path, nargs='+', help='Original Development310 files')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--save', action='store_true', help='Save a new private report and ledger')
    args = parser.parse_args()
    if args.mt5 and args.reference:
        parser.error('--mt5 already reads all local reference files')
    if args.files and not args.reference:
        parser.error('Supply --reference for the first-trace cross-check')
    try:
        paths = sorted(dev.FILES.glob(NAME+'_*.csv')) if args.mt5 else args.files
        refs = sorted(dev.FILES.glob(dev.NAME+'_*.csv')) if args.mt5 else args.reference
        report, ledger = run(paths, refs, args.manifest)
        if args.save and ledger is not None:
            folder = save(report, ledger)
            print('Private results in', folder.relative_to(base.ROOT.parent.parent), file=sys.stderr)
        print(json.dumps(report, indent=2, allow_nan=False))
        if not paths:
            sys.exit('No Feasibility310 export found. Check the separate EURUSD M15 demo chart.')
        if report['coverage']['unknown']:
            sys.exit('Incomplete coverage. Any point estimates use checked pairs only.')
    except ValueError as exc:
        sys.exit('Feasibility audit stopped. '+str(exc))
    except OSError:
        sys.exit('Feasibility audit stopped. Check the local export and output directories.')
