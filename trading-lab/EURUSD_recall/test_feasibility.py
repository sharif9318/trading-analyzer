"""Paired export checks without accessing a live broker or terminal."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_feasibility as build
import feasibility as f
from test_development_quotes import csv as original_csv, record, synthetic


def paired(case, key=1, result='target'):
    first = record(case, key, result)
    second = {**first, 'entry_ms': str(int(first['entry_ms'])+100)}
    return dict(first, study=build.NAME, signal_seconds=str(case.entry-900),
                **{'next_'+k: second[k] for k in build.FIRST})


def export(path, records):
    fields = build.HEADER.split(',')
    lines = [build.HEADER] + [','.join(row[k] for k in fields) for row in records]
    path.write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    return path


class FeasibilityImportTests(unittest.TestCase):
    def test_verified_reader_and_no_overwrite(self):
        script = build.build().decode('ascii')
        self.assertIn('FileWrite(fh,"'+build.HEADER.replace(',', '","')+'")', script)
        self.assertIn('if(FileIsExist(file))', script)
        self.assertIn('ACCOUNT_TRADE_MODE_DEMO', script)
        self.assertNotRegex(script, 'OrderSend|CTrade|WebRequest|#import|#include|FileDelete')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'reader.mq5'
            path.write_bytes(b'keep')
            with self.assertRaisesRegex(ValueError, 'Existing reader'):
                build.write(path)
            self.assertEqual(path.read_bytes(), b'keep')

    def test_repricing_and_shared_final_mark(self):
        for side in (1, -1):
            case = synthetic(side=side)
            for result in ('stop', 'target', 'timeout'):
                pair = f.validate(paired(case, result=result), case)
                self.assertTrue(pair.feasible)
                self.assertEqual((pair.first.delay_ms, pair.later.delay_ms), (100, 200))
                self.assertEqual(pair.later.outcome, result)
        case = synthetic()
        # The second ask changes risk and timeout R. The closing bid stays fixed.
        changed = dict(paired(case, result='timeout'), next_bid='1.10100', next_ask='1.10120',
                       before_stop_mfe_R='0.90000000000000', next_risk_pips='12.0000000000',
                       next_stop_or_final_R='-0.83333333333333')
        pair = f.validate(changed, case)
        self.assertAlmostEqual(pair.later.risk_pips, 12.)
        self.assertAlmostEqual(pair.later.gross, -10/12)
        with self.assertRaisesRegex(ValueError, 'shared exit'):
            f.validate(dict(paired(synthetic(side=-1), result='timeout'),
                            next_bid='1.09990', next_stop_or_final_R='-0.50000000000000'),
                       synthetic(side=-1))

    def test_decision_uses_only_first_quote(self):
        case = synthetic(side=-1)
        row = paired(case)
        equality = dict(row, ask='1.10100', stop_ms=row['entry_ms'],
                        baseline_trigger_ms=row['entry_ms'], baseline_result='stop',
                        before_stop_mfe_R='0.00000000000000', stop_or_final_R='-1.00000000000000')
        pair = f.validate(equality, case)
        self.assertFalse(pair.feasible)
        self.assertEqual(pair.later.outcome, 'target')
        # The later ask can stop both traces immediately, despite a clean first quote.
        row = paired(case, result='stop')
        for prefix in ('', 'next_'):
            for key in ('stop_ms', 'baseline_trigger_ms'):
                row[prefix+key] = row['next_entry_ms']
            row[prefix+'before_stop_mfe_R'] = '0.00000000000000'
        row['next_ask'] = '1.10110'
        pair = f.validate(row, case)
        self.assertTrue(pair.feasible)
        self.assertAlmostEqual(pair.later.gross, -1.1)
        with self.assertRaises(ValueError):
            f.validate(dict(row, next_ask='1.10010', next_stop_ms='900600',
                            next_baseline_trigger_ms='900600'), case)

    def test_wrong_window_identity_or_timing(self):
        case = synthetic()
        row = paired(case)
        for k, bad in dict(signal_seconds='1', study=f.dev.NAME, target_R='1.00',
                           symbol='other', history_error='4401', ticks_seen='20',
                           bars_attempted='19', bid='1.10001', next_bid='1.09799',
                           next_ask='1.09900', next_risk_pips='1.0000000000',
                           next_before_stop_mfe_R='nan', next_stop_ms='0',
                           next_entry_ms=row['entry_ms'], next_baseline_result='timeout',
                           baseline_trigger_ms='900150').items():
            with self.subTest(k=k), self.assertRaises(ValueError):
                f.validate(dict(row, **{k: bad}), case)
        for ms in ('900050', '930000'):
            with self.assertRaises(ValueError):
                f.validate(dict(paired(case, result='timeout'), next_entry_ms=ms), case)
        # The original target cannot trigger on an unchanged second quote.
        with self.assertRaisesRegex(ValueError, 'contradicts'):
            f.validate(dict(row, baseline_trigger_ms=row['next_entry_ms']), case)
        with self.assertRaisesRegex(ValueError, 'Identical entry prices'):
            f.validate(dict(row, next_baseline_trigger_ms='900301'), case)

    def test_retries_and_reference_conflicts(self):
        cases = [synthetic(), synthetic(1800, -1)]
        one, two = paired(cases[0]), paired(cases[1], 2)
        failed = dict(two, status='next_quote_late', bars_attempted='1', ticks_seen='1')
        for k in build.FIRST + build.NEXT:
            failed[k] = ''
        with self.assertRaises(ValueError):
            f.validate(dict(failed, next_ask='1.10010'), cases[1])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ref = original_csv(root/'original.csv', [record(cases[0])])
            a = export(root/'first.csv', [one, failed])
            b = export(root/'retry.csv', [two])
            coverage, pairs = f.read_batches([a], cases, [ref])
            self.assertEqual((len(pairs), coverage['unknown'], coverage['matched_first_traces']),
                             (1, 1, 1))
            self.assertEqual(coverage['unresolved_reasons'], {'next_quote_late': 1})
            for paths in ([b, a], [a, b, b]):
                coverage, pairs = f.read_batches(paths, cases, [ref])
                self.assertEqual(coverage['failed_then_checked'], 1)
                self.assertEqual([p.first.entry for p in pairs], [900, 1800])
            conflict = export(root/'changed.csv', [dict(one, next_entry_ms='900201')])
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                f.read_batches([a, conflict], cases, [ref])
            different = original_csv(root/'other.csv', [dict(record(cases[0]), ticks_seen='999')])
            with self.assertRaisesRegex(ValueError, 'first trace changed'):
                f.read_batches([a], cases, [different])
            with self.assertRaises(ValueError):
                f.read_batches([ref], cases, [])
            b.write_bytes(b.read_bytes()[:-1])
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                f.read_batches([a, b], cases, [ref])

    def test_no_pairs_no_scoring(self):
        with patch.object(f.base, 'universe', return_value=[synthetic()]), \
                patch.object(f.gate_audit, 'candle_rows') as replay:
            result, ledger = f.run([], [])
        replay.assert_not_called()
        self.assertIsNone(ledger)
        self.assertEqual(result['coverage']['unknown'], 1)

    @unittest.skipUnless(len(list((f.base.ROOT.parent/'private').glob('earlier-history-*/raw'))) == 1,
                         'Requires the saved private history')
    def test_frozen_decisions_and_synthetic_pairs(self):
        rows = f.gate_audit.candle_rows()
        cases = [synthetic(c.entry, c.side) for c in f.base.universe()]
        records = [paired(c, i, ('stop', 'target', 'timeout')[i % 3])
                   for i, c in enumerate(cases, 1)]
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(f.base, 'universe', return_value=cases), \
                patch.object(f.gate_audit, 'candle_rows', return_value=rows):
            root = Path(folder)
            reference = original_csv(root/'original.csv', [dict(r, study=f.dev.NAME) for r in records])
            data = export(root/'paired.csv', records)
            complete, ledger = f.run([data], [reference])
            self.assertEqual(complete['coverage']['matched_first_traces'], 310)
            self.assertEqual(complete['pooled']['expanding']['checked'], 61)
            self.assertEqual(complete['pooled']['rolling_12']['checked'], 49)
            self.assertEqual(complete['pooled']['later_pool_targets'], 104)
            self.assertTrue(ledger.checked.all())
            partial = export(root/'subset.csv', records[1:-1])
            report, ledger = f.run([partial], [reference])
            self.assertEqual(report['coverage']['unknown'], 2)
            self.assertEqual(len(ledger), 310)
            missing = ledger.loc[~ledger.checked, ['feasible', 'first_gross', 'later_gross']]
            self.assertTrue(missing.isna().all().all())
            self.assertFalse(report['execution_research_pass'])
            with patch.object(f.base, 'ROOT', root/'study'):
                saved = f.save(report, ledger)
                self.assertTrue((saved/'summary.json').is_file())
                self.assertEqual(len((saved/'pairs.csv').read_text().splitlines()), 311)
            unverified, _ = f.run([data], [])
            self.assertIn('reference_warning', unverified)


if __name__ == '__main__':
    unittest.main()
