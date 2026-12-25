"""Standalone data, quote retry and pipeline checks without a running terminal."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_development as build
import development_quotes as q


def synthetic(entry=900, side=1):
    return build.Case(entry, side, 1.10, .001/.75,
                      ((110000, 110200, 109800, 110020),)*20, 10, .001, 'ambiguous')


def record(case, key=1, result='target'):
    ms = case.entry*1000+100
    # Leave a later stop in a target trace. A target still pays exactly 1.5R.
    stop = ms+500 if result != 'timeout' else 0
    value = -1.1 if stop else (0.1 if case.side == 1 else -0.3)
    info = dict(case_id=key, entry_seconds=case.entry, side=case.side, status='checked',
                bars_attempted=20, history_error=0, ticks_seen=1000, bid='1.10000',
                ask='1.10010', entry_ms=ms, risk_pips='10.0000000000',
                before_stop_mfe_R=format(1.6 if result == 'target' else .5, '.14f'),
                stop_ms=stop, stop_or_final_R=format(value, '.14f'), baseline_result=result,
                baseline_trigger_ms=ms+200 if result == 'target' else stop, target_R='1.50',
                symbol='EURUSD', server=build.SERVER, study=build.NAME)
    return {k: str(v) for k, v in info.items()}


def csv(path, records):
    lines = [build.HEADER] + [','.join(row[k] for k in q.FIELDS) for row in records]
    path.write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    return path


class ReaderTests(unittest.TestCase):
    def test_pinned_engine_population_and_no_overwrite(self):
        script = build.build().decode('ascii')
        template = (build.ROOT/build.TEMPLATE).read_text()
        def engine(text):
            return text[text.index('bool ContextOK()'):text.index('void OnStart()')]
        self.assertEqual(engine(script), engine(template))
        self.assertIn('const int ExpectedOHLC[24800]', script)
        self.assertIn('LastCase=310;', script)
        self.assertIn('if(FileIsExist(file))', script)
        self.assertNotRegex(script, 'OrderSend|CTrade|WebRequest|#import|#include|FileDelete')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'existing.mq5'
            path.write_bytes(b'preserve me')
            with self.assertRaisesRegex(ValueError, 'Existing reader'):
                build.write(path)
            self.assertEqual(path.read_bytes(), b'preserve me')

    def test_long_short_barriers_and_timeout(self):
        for side in (1, -1):
            case = synthetic(side=side)
            for outcome, gross in [('target', 1.5), ('stop', -1.1),
                                   ('timeout', .1 if side == 1 else -.3)]:
                result = q.validate(record(case, result=outcome), case)
                self.assertEqual((result.outcome, result.gross), (outcome, gross))
                self.assertEqual((result.spread_points, result.delay_ms), (10, 100))
        case = synthetic()
        early = record(case, result='stop')
        early.update(ask='1.10100', stop_ms=early['entry_ms'], baseline_trigger_ms=early['entry_ms'],
                     before_stop_mfe_R='0.00000000000000', stop_or_final_R='-1.00000000000000')
        self.assertEqual(q.validate(early, case).gross, -1.)

    def test_reject_invalid_identity_coverage_or_price(self):
        case = synthetic()
        good = record(case)
        for field, bad in dict(entry_seconds='1800', side='-1', server='other', symbol='other',
                               study='old', target_R='1.75', history_error='4401',
                               ticks_seen='19', bars_attempted='19', entry_ms='930000',
                               bid='1.09999', ask='1.10000', risk_pips='nan',
                               before_stop_mfe_R='0.00000000000000', stop_ms='0',
                               baseline_trigger_ms=good['stop_ms'], status='partial',
                               baseline_result='stop', stop_or_final_R='-3.00000000000000').items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                q.validate({**good, field: bad}, case)
        with self.assertRaises(ValueError):
            q.validate(dict(record(case, result='timeout'), baseline_trigger_ms='900200'), case)

    def test_retry_unknown_conflict_and_incomplete_file(self):
        cases = [synthetic(), synthetic(1800, -1), synthetic(2700)]
        first = record(cases[0])
        second = record(cases[1], 2, 'stop')
        failed = dict(second, status='history_unavailable', history_error='4401', ticks_seen='55')
        for name in q.FIELDS[7:16]:
            failed[name] = ''
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            a = csv(path/'a.csv', [first, failed])
            b = csv(path/'b.csv', [second])
            status, quotes = q.read_batches([a], cases)
            self.assertEqual((status['failed_unresolved'], status['missing_without_attempt']), (1, 1))
            self.assertEqual(status['target_count_bounds'], [1, 3])
            self.assertEqual(status['retry_ranges'], [dict(FirstCase=2, LastCase=3)])
            self.assertEqual(len(quotes), 1)
            for batch in ([a, b, b], [b, a]):
                status, quotes = q.read_batches(batch, cases)
                self.assertEqual(status['target_count_bounds'], [1, 2])
                self.assertEqual(status['failed_then_checked'], 1)
                self.assertEqual(status['retry_ranges'], [dict(FirstCase=3, LastCase=3)])
                self.assertEqual([x.outcome for x in quotes], ['target', 'stop'])
            for records in ([first, first], [dict(first, ticks_seen='999')],
                            [dict(first, case_id='4')], [dict(failed, bid='1.10000')]):
                bad = csv(path/'bad.csv', records)
                with self.assertRaises(ValueError):
                    q.read_batches([a, bad], cases)
            b.write_bytes(b.read_bytes()[:-2])
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                q.read_batches([b], cases)

    def test_missing_data_never_produces_a_scorecard(self):
        with patch.object(q, 'universe', return_value=[synthetic()]), \
                patch.object(q.gate_audit, 'candle_rows') as replay:
            result = q.run([])
        replay.assert_not_called()
        self.assertEqual(result['coverage']['unknown'], 1)
        self.assertIsNone(result['gate_audit'])


@unittest.skipUnless(len(list((build.ROOT.parent/'private').glob('earlier-history-*/raw'))) == 1,
                     'Requires the saved private history')
class MatchedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = q.gate_audit.candle_rows()

    def test_partial_bounds_match_every_shared_assignment(self):
        rows = self.rows
        take = rows['expanding'].to_numpy()
        missing = [int(q.np.flatnonzero(take)[0]), int(q.np.flatnonzero(~take)[0])]
        quotes = [q.Quote(row.entry, row.sign, 50, 10, 5., 'target' if i%4 == 0 else 'stop',
                          1.5 if i%4 == 0 else -1.15)
                  for i, row in enumerate(rows.itertuples()) if i not in missing]
        for invalid in (quotes[::-1], [quotes[0], *quotes], [replace(quotes[0], entry=-1)]):
            with self.assertRaisesRegex(ValueError, 'partial quotes'):
                q.coverage_bounds(rows, invalid)
        bounds = q.coverage_bounds(rows, quotes)['pooled']
        self.assertEqual(bounds['rules']['expanding']['unknown_selected'], 1)
        # Reassigning candle labels cannot affect quote coverage bounds.
        other = rows.assign(outcome='target', r_low=1.5, r_high=1.5, risk_pips=100.)
        self.assertEqual(q.coverage_bounds(other, quotes)['pooled'], bounds)
        possible = []
        for choices in product((False, True), repeat=2):
            full = quotes.copy()
            for i, win in sorted(zip(missing, choices)):
                row = rows.iloc[i]
                full.insert(i, q.Quote(row.entry, row.sign, 20, 10, 5.,
                                       'target' if win else 'stop', 1.5 if win else -2.1))
            possible.append(q.matched(rows, full))
        for key, data in bounds['rules'].items():
            cards = [q.gate_audit.c.card(frame, key) for frame in possible]
            for metric in ('precision', 'recall'):
                values = [card[metric+'_low'] for card in cards]
                self.assertEqual(data[metric], [min(values), max(values)])
            scenarios = [card['low']['extra_005R'] for card in cards]
            self.assertAlmostEqual(data['net_R_upper']['extra_005R'], max(s['net_R'] for s in scenarios))
            self.assertAlmostEqual(data['min_drawdown_005R'], min(s['max_dd_R'] for s in scenarios))
            self.assertAlmostEqual(data['net_R_upper']['extra_half_pip'],
                                   max(x['low']['extra_half_pip']['net_R'] for x in cards)
                                   + .1*data['unknown_selected'])

    def test_all_310_synthetic_quotes_and_original_flags(self):
        rows = self.rows
        cases = [synthetic(c.entry, c.side) for c in build.universe()]
        records = [record(c, i, ['target', 'stop', 'timeout'][i % 3])
                   for i, c in enumerate(cases, 1)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(q, 'universe', return_value=cases), \
                patch.object(q.gate_audit, 'candle_rows', return_value=rows):
            batch = csv(Path(tmp)/'test.csv', records)
            report = q.run([batch])
            _, quotes = q.read_batches([batch], cases)
            partial = q.run([csv(Path(tmp)/'partial.csv', records[1:-1])], bounds=True)
            self.assertIsNone(partial['gate_audit'])
            self.assertIsNone(partial['quotes'])
            self.assertEqual(partial['coverage']['retry_ranges'],
                             [dict(FirstCase=1, LastCase=1), dict(FirstCase=310, LastCase=310)])
            self.assertEqual(partial['coverage_bounds']['pooled']['candidates'], 310)
        self.assertEqual(report['coverage']['checked'], 310)
        self.assertEqual(report['quotes']['outcomes'], {'target': 103, 'stop': 104, 'timeout': 103})
        pooled = report['gate_audit']['pooled']
        self.assertEqual(pooled['ambiguous'], 0)
        self.assertEqual(pooled['expanding']['rules']['agreement']['selected'], 61)
        self.assertEqual(pooled['rolling_12']['rules']['agreement']['selected'], 49)
        for bad in (quotes[:-1], list(reversed(quotes)),
                    [replace(quotes[0], side=-quotes[0].side), *quotes[1:]]):
            with self.assertRaisesRegex(ValueError, 'unmatched'):
                q.matched(rows, bad)


if __name__ == '__main__':
    unittest.main()
