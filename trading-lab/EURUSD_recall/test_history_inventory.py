"""Coverage tests use timestamps only after the breakout decision."""
import unittest
from unittest.mock import patch

import history_inventory as audit
from history_inventory import np, pd


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.stop = pd.Timestamp('2021-04-01')
        self.m = pd.DataFrame(dict(time=pd.date_range(
            '2021-01-04', self.stop, freq='15min', inclusive='left')))
        self.h = self.m.iloc[::4].reset_index(drop=True)
        self.entry = pd.DatetimeIndex(['2021-02-01 09:15', '2021-02-02 09:15', '2021-03-15 09:15'])
        self.signals = pd.DataFrame(dict(
            entry=self.entry.as_unit('s').asi8, sign=[1, -1, 1],
            last_input_m15=self.entry-pd.Timedelta('15min'),
            last_input_h1=self.entry.floor('h')-pd.Timedelta('1h'), h1_distance=[1., -1., .5]))

    def test_earliest_day_requires_both_histories_before_first_possible_signal(self):
        day = pd.Timestamp('2021-02-01')
        h = self.h.loc[self.h.time < day + pd.Timedelta('8h')].tail(500)
        m = self.m.loc[self.m.time <= day + pd.Timedelta('8h')].tail(500)
        self.assertEqual(audit.first_ready_day(m, h), day)
        for frames in ((m.assign(time=m.time+pd.Timedelta('15min')), h),
                       (m, h.assign(time=h.time+pd.Timedelta('1h')))):
            self.assertEqual(audit.first_ready_day(*frames), day+pd.Timedelta('1D'))
        with self.assertRaisesRegex(ValueError, 'Insufficient'):
            audit.first_ready_day(m, h.tail(499))

    def test_short_day_and_later_indicators_are_distinct(self):
        def shortened(df):
            return df.loc[~df.time.between('2021-02-01 19:00', '2021-02-01 23:59')]
        result = audit.coverage(self.signals, shortened(self.m), shortened(self.h), self.stop)
        self.assertEqual(result.calendar_exception.tolist(), [True, False, False])
        self.assertEqual(result.h1_gap.tolist(), [False, True, False])
        self.assertEqual(result.m15_gap.tolist(), [False, True, False])
        self.assertEqual(result.ema_pass.tolist(), [True, False, True])
        self.assertTrue(result.immediate_complete.all() and result.delayed_complete.all())

    def test_missing_windows_do_not_shift_or_drop_rows(self):
        omissions = [t + pd.Timedelta(minutes=15*i) for t, i in zip(self.entry, [0, 20, 5])]
        m = self.m.loc[~self.m.time.isin(omissions)]
        coverage = audit.coverage(self.signals, m, self.h, self.stop)
        self.assertEqual(coverage.immediate_complete.tolist(), [False, True, False])
        self.assertEqual(coverage.delayed_complete.tolist(), [True, False, False])
        self.assertEqual(len(coverage), 3)
        with self.assertRaisesRegex(ValueError, 'identities'):
            audit.coverage(self.signals.iloc[::-1], m, self.h, self.stop)

    def test_no_window_borrows_overlap_candles(self):
        end = self.entry[0] + pd.Timedelta(hours=5)
        coverage = audit.coverage(self.signals.head(1), self.m, self.h, end)
        self.assertTrue(coverage.immediate_complete.item())
        self.assertFalse(coverage.delayed_complete.item())

    def test_indicator_interval_boundaries_and_short_history(self):
        times = pd.DatetimeIndex(self.h.time)
        gap = times[150]
        times = times.delete(150)
        valid = [times[648], times[649]]
        result = audit.spans_gaps(times, valid, pd.DatetimeIndex([gap]))
        np.testing.assert_array_equal(result, [True, False])
        with self.assertRaisesRegex(ValueError, 'warm-up'):
            audit.spans_gaps(times, [times[498]], pd.DatetimeIndex([]))

    def test_counts_are_deduplicated_and_include_rejections(self):
        def shortened(df):
            return df.loc[~df.time.between('2021-02-01 19:00', '2021-02-01 23:59')]
        batch = ({'sessions': {'weekend_days_in_window': 0}}, shortened(self.m), shortened(self.h))
        with patch.object(audit.history, 'inspect_batch', return_value=batch), \
                patch.object(audit.history, 'OVERLAP', self.stop), \
                patch.object(audit, 'scan', return_value=(self.signals, {})):
            report, flags = audit.inventory(None)
        self.assertEqual(report['first_breaks']['flagged_once'], 2)
        self.assertEqual(report['ema_candidates']['flagged_once'], 1)
        self.assertEqual(report['ema_candidates']['without_flag'], 1)
        self.assertEqual(flags.review.tolist(), [True, True, False])
        self.assertEqual(flags.unresolved.tolist(), [True, True, False])
        self.assertEqual(report['status'], 'coverage_review')
        self.assertFalse(report['scored'])
        self.assertFalse({'outcome', 'exit_bar', 'r_low', 'r_high'} & set(flags))

    def test_verified_calendar_keeps_flags_and_rejects_windows_crossing_close(self):
        m = pd.DataFrame(dict(time=pd.date_range('2021-11-01', '2021-12-24 18:45', freq='15min')))
        h = m.iloc[::4]
        entry = pd.date_range('2021-12-24 13:30', periods=3, freq='15min')
        signals = self.signals.assign(entry=entry.as_unit('s').asi8, h1_distance=1.,
                                      last_input_m15=entry-pd.Timedelta('15min'),
                                      last_input_h1=entry.floor('h')-pd.Timedelta('1h'))
        batch = ({'sessions': {'weekend_days_in_window': 0}, 'status': 'structure_verified'}, m, h)
        with patch.object(audit.history, 'inspect_batch', return_value=batch), \
                patch.object(audit.history, 'OVERLAP', pd.Timestamp('2021-12-25')), \
                patch.object(audit, 'scan', return_value=(signals, {})):
            report, flags = audit.inventory(None)
        self.assertTrue(flags.review.all())
        self.assertEqual(flags.immediate_complete.tolist(), [True, True, False])
        self.assertEqual(flags.delayed_complete.tolist(), [True, False, False])
        self.assertEqual(flags.resolved.tolist(), [True, False, False])
        self.assertEqual(flags.unresolved.tolist(), [False, True, True])
        self.assertEqual(report['ema_candidates']['flagged_once'], 3)
        self.assertEqual(report['ema_candidates']['resolved'], 1)
        self.assertEqual(report['ema_candidates']['unresolved'], 2)
        self.assertEqual(report['status'], 'coverage_review')


if __name__ == '__main__':
    unittest.main()
