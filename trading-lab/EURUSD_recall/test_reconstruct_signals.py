"""Offline tests for the EURUSD breakout setup reconstruction."""
import unittest

import reconstruct_signals as r
from reconstruct_signals import np, pd


DAY = pd.Timestamp('2024-06-12')
END = DAY + pd.Timedelta(days=1)


def at(hour, minute=0):
    return DAY + pd.Timedelta(hours=hour, minutes=minute)


def bars(step):
    t = pd.date_range(DAY - 500 * step, END, freq=step, inclusive='left')
    return pd.DataFrame(dict(time=t, high=101., low=99., close=100.))


def move(frame, t, side):
    frame.loc[frame.time == t, ['low', 'close', 'high']] = np.array([99., 100., 101.]) + 2 * side


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.m, self.h = bars(r.QUARTER), bars(r.HOUR)

    def run_day(self):
        return r.reconstruct(self.m, self.h, DAY, END)

    def test_hour_boundary_uses_just_completed_bar_even_without_entry_candle(self):
        move(self.m, at(8, 45), 1)
        move(self.h, at(7), -1)
        move(self.h, at(8), 1)
        move(self.h, at(9), -1)
        full, _ = self.run_day()
        self.assertEqual(len(full), 1)
        self.assertEqual(full.last_input_h1.iloc[0], at(8))
        self.assertEqual(pd.to_datetime(full.entry.iloc[0], unit='s'), at(9))
        self.m = self.m[self.m.time < at(9)]
        self.h = self.h[self.h.time < at(9)]
        truncated, _ = self.run_day()
        pd.testing.assert_frame_equal(full, truncated)

    def test_first_rejection_ends_day_even_if_later_break_would_pass(self):
        move(self.h, at(7), -1)
        move(self.m, at(8), 1)
        move(self.m, at(8, 15), -1)
        signals, counts = self.run_day()
        self.assertTrue(signals.empty)
        self.assertEqual(counts['ema_rejected'], 1)
        # An exact touch does not trigger. The 08:15 short then qualifies.
        self.m.loc[self.m.time == at(8), 'close'] = 101.
        signals, _ = self.run_day()
        self.assertEqual(signals.sign.tolist(), [-1])
        self.assertEqual(signals.boundary.tolist(), [99.])

    def test_last_scan_slot_and_cutoff(self):
        move(self.h, at(16), 1)
        move(self.m, at(17), 1)
        signals, counts = self.run_day()
        self.assertTrue(signals.empty)
        self.assertEqual(counts['days_without_break'], 1)
        move(self.m, at(16, 45), 1)
        signals, _ = self.run_day()
        self.assertEqual(signals.last_input_m15.tolist(), [at(16, 45)])

    def test_missing_reference_scan_hourly_and_warmup_bars(self):
        move(self.m, at(8, 45), 1)
        move(self.h, at(8), 1)
        for m, h, message in [
            (self.m[self.m.time != at(3)], self.h, 'reference'),
            (self.m[self.m.time != at(8, 15)], self.h, 'before the first break'),
            (self.m, self.h[self.h.time != at(8)], 'final completed'),
            (self.m, self.h[self.h.time != at(6)], 'Gap'),
            (self.m, self.h.iloc[12:], 'warm-up'),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                r.reconstruct(m, h, DAY, END)

    def test_archive_signal_identity(self):
        counts = r.verify()
        self.assertEqual(counts['days_without_box'], 20)
        self.assertEqual(counts['scan_days_without_box'], 5)
        self.assertEqual(counts['first_breaks'], 985)
        self.assertEqual(counts['ema_rejected'], 375)
        self.assertEqual(counts['accepted'], 610)


if __name__ == '__main__':
    unittest.main()
