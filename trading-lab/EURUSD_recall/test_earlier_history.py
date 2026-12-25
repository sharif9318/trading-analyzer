"""Offline checks for the two-series export. These never access a terminal."""
from pathlib import Path
import tempfile
import unittest

import earlier_history as history
from earlier_history import pd


class SessionResolutionTests(unittest.TestCase):
    def setUp(self):
        self.days = pd.to_datetime(['2021-12-24', '2021-12-31'])
        m15 = [pd.date_range(day, periods=76, freq='15min') for day in self.days]
        self.m = pd.DataFrame(dict(time=m15[0].union(m15[1])))
        self.h = self.m.iloc[::4].copy()
        self.raw = pd.to_datetime(['2021-01-01', '2021-12-24 19:00', '2021-12-31 19:00'],
                                  format='mixed')

    def test_only_exact_2021_sessions_resolve_their_raw_flags(self):
        expected = ['2021-01-01', '2021-12-24', '2021-12-31']
        result = history.calendar_review(self.m, self.h, self.raw)
        self.assertEqual(result, dict(resolved_dates=expected, unresolved_dates=[]))
        other = self.raw.append(pd.to_datetime(['2022-01-03', '2022-12-24']))
        result = history.calendar_review(self.m, self.h, other)
        self.assertEqual(result['unresolved_dates'], ['2022-01-03', '2022-12-24'])

    def test_early_or_late_bar_and_new_year_trading_conflict_with_schedule(self):
        for frame in [self.m, self.h]:
            def review(altered):
                m = altered if frame is self.m else self.m
                h = altered if frame is self.h else self.h
                return history.calendar_review(m, h, self.raw)['unresolved_dates']

            self.assertEqual(review(frame.iloc[1:]), ['2021-12-24'])
            self.assertEqual(review(frame.iloc[:-1]), ['2021-12-31'])
            self.assertEqual(review(frame.drop(frame.index[10])), ['2021-12-24'])
            for when in ('2021-01-01 00:00', '2021-12-24 19:00', '2021-12-31 23:00'):
                added = pd.DataFrame(dict(time=[pd.Timestamp(when)]))
                self.assertEqual(review(pd.concat([frame, added]).sort_values('time')), [when[:10]])

    def test_twenty_full_intervals_must_end_by_the_actual_close(self):
        for day in self.days:
            entries = pd.date_range(day+pd.Timedelta('13h45min'), periods=3, freq='15min')
            # 14:00 uses the shortened 18:45 bar, even though all 20 opens exist.
            self.assertEqual(history.complete_windows(entries, self.m.time).tolist(),
                             [True, False, False])
            self.assertEqual(history.complete_windows(entries, self.m.time, 1).tolist(),
                             [False, False, False])
        jan = pd.date_range('2021-01-01', periods=20, freq='15min')
        self.assertFalse(history.complete_windows(jan[:1], jan).item())
        ordinary = pd.date_range('2021-12-23 14:00', periods=20, freq='15min')
        self.assertTrue(history.complete_windows(ordinary[:1], ordinary).item())

    def test_strict_timestamp_checks(self):
        entries = self.m.time.iloc[:1]
        for times in (self.m.time.iloc[::-1], self.m.time.dt.tz_localize('UTC'),
                      pd.concat([entries, self.m.time]), self.m.time+pd.Timedelta('1min')):
            with self.assertRaises(ValueError):
                history.complete_windows(entries, times)
        for delay in (-1, .5, True):
            with self.assertRaises(ValueError):
                history.complete_windows(entries, self.m.time, delay)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.prefix = 'EURUSDEarlier_100_1_'
        self.manifest = self.root/(self.prefix+'manifest.csv')

    def batch(self):
        # One synthetic hour per earlier month deliberately leaves missing
        # days. The only real prices used here are in the pinned overlap.
        counts = []
        for label, size in [('M15', 4), ('H1', 1)]:
            lines = [history.HEADER]
            for month in pd.date_range(history.START, history.OVERLAP, inclusive='left', freq='MS'):
                for bar in range(size):
                    t = month + pd.Timedelta(minutes=15*bar)
                    lines.append(f'{t:%Y-%m-%d %H:%M},1.00000,1.10000,0.90000,1.00000,'
                                 f'{8//size},10,0.00001,5,{history.SERVER}')
            with (history.ROOT/'inputs'/f'EURUSD_{label}_bars.csv').open() as f:
                lines.extend(row.rstrip() for row in f if row.startswith('2022-11-'))
            (self.root/(self.prefix+label+'.csv')).write_text('\r\n'.join(lines)+'\r\n')
            counts.append(len(lines)-1)
        self.manifest.write_text(history.MARKER+'\r\ncomplete,EURUSD,'+history.SERVER+
                                 f',2021-01-01 00:00,2022-12-01 00:00,{counts[0]},{counts[1]}\r\n')
        return self.root/(self.prefix+'M15.csv'), self.root/(self.prefix+'H1.csv')

    def test_complete_marker_cannot_hide_missing_weekdays(self):
        self.batch()
        result = history.validate(history.discover(self.root))
        self.assertEqual(result['overlap'], {'M15': 2108, 'H1': 527})
        self.assertEqual(result['status'], 'coverage_review')
        self.assertGreater(result['weekdays_missing_range_or_exit_coverage'], 0)
        self.assertFalse(result['merged'])

    def test_missing_mixed_or_duplicate_batches(self):
        self.manifest.with_suffix('.csv.partial').touch()
        with self.assertRaisesRegex(ValueError, 'No completed'):
            history.discover(self.root)
        m, h = self.batch()
        h.rename(self.root/'EURUSDEarlier_101_1_H1.csv')
        with self.assertRaisesRegex(ValueError, 'Missing'):
            history.validate(self.manifest)
        (self.root/'EURUSDEarlier_101_1_manifest.csv').touch()
        with self.assertRaisesRegex(ValueError, 'Multiple'):
            history.discover(self.root)

    def test_manifest_identity_and_provider_completion(self):
        self.batch()
        original = self.manifest.read_text()
        for field in ['complete', 'EURUSD', 'XMGlobal-MT5 5', '2021-01-01', '2022-12-01']:
            self.manifest.write_text(original.replace(field, 'wrong'))
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                history.validate(self.manifest)
        self.manifest.write_text(original.rsplit(',', 1)[0]+',1\n')
        with self.assertRaisesRegex(ValueError, 'count'):
            history.validate(self.manifest)

    def test_invalid_price_identity_order_grid_and_month(self):
        m, _ = self.batch()
        text = m.read_text()
        for old, new in [('XMGlobal-MT5 5', 'wrong'), ('0.00001,5', '0.0001,4'),
                         ('0.90000', '1.01000'), ('1.10000', 'nan'), ('00:15', '00:00'),
                         ('00:15', '00:16'), ('2021-01-01', '2020-01-01')]:
            m.write_text(text.replace(old, new, 1))
            with self.assertRaises(ValueError):
                history.validate(self.manifest)
        m.write_text(text.replace('2021-02-01', '2021-01-02'))
        with self.assertRaisesRegex(ValueError, 'month'):
            history.validate(self.manifest)

    def test_cross_timeframe_and_frozen_spread_checks(self):
        m, h = self.batch()
        original = h.read_text()
        h.write_text(original.replace('1.10000', '1.20000', 1))
        with self.assertRaisesRegex(ValueError, 'OHLCV'):
            history.validate(self.manifest)
        h.write_text(original)
        lines = m.read_text().splitlines()
        row = lines[-1].split(',')
        row[6] = str(int(row[6])+1)
        lines[-1] = ','.join(row)
        m.write_text('\n'.join(lines)+'\n')
        with self.assertRaisesRegex(ValueError, 'overlap'):
            history.validate(self.manifest)

    def test_script_has_expected_guards_and_publishes_marker_last(self):
        source = (history.ROOT/'ExportEarlierEURUSD.mq5').read_text()
        for token in [history.HEADER, history.MARKER, 'ACCOUNT_TRADE_MODE_DEMO',
                      'SYMBOL_CHART_MODE_BID', 'SERIES_SYNCHRONIZED', 'expected!=count',
                      'err!=0 || count<=0', 'start==TO_DATE', 'FileMove(name+".partial",0,name,0)']:
            self.assertIn(token, source)
        self.assertLess(source.rindex('ExportBars('), source.rindex('Manifest('))
        for token in ['OrderSend', 'CTrade', 'FileDelete', 'FILE_REWRITE', 'WebRequest',
                      'ChartApplyTemplate', '#import', '#include', 'ExpertRemove']:
            self.assertNotIn(token, source)


if __name__ == '__main__':
    unittest.main()
