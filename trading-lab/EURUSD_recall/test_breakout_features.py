"""Offline checks for breakout features, independent of any labels."""
import unittest

import numpy as np
import pandas as pd

from breakout_features import FEATURES, panel
import study


class BreakoutFeaturesTests(unittest.TestCase):
    def setUp(self):
        # At 10:00 the latest completed broker block runs from 04:00 to 08:00.
        time = pd.date_range('2024-01-02', periods=40, freq='15min')
        close = np.arange(101., 141.)
        m = pd.DataFrame(dict(time=time, open=close-1, high=close+1,
                              low=close-1, close=close, tick_volume=2))
        # Four wider candles. The first has a gap which counts in true range.
        m.loc[35:38, 'high'] += 2
        m.loc[35, ['open', 'low']] += 0.5
        self.m = m
        self.h = m.resample('h', on='time').agg(dict(
            open='first', high='max', low='min', close='last', tick_volume='sum'
        )).reset_index()
        entry = (time[-1] + pd.Timedelta('15min')).value // 10**9
        self.d = pd.DataFrame(dict(entry=[entry], sign=[1], boundary=[139.]), index=[13])

    def test_signed_features_and_pre_signal_windows(self):
        long = panel(self.d, self.m, self.h)
        short = panel(self.d.assign(sign=-1, boundary=141.), self.m, self.h)
        self.assertEqual(long.columns.tolist(), FEATURES)
        np.testing.assert_allclose(long.loc[13], [1, 2, .5, 16/17])
        np.testing.assert_allclose(short.loc[13], [1, 2, .5, -16/17])
        # The last pre-signal return reverses one unit. Enlarging the signal
        # itself changes its breakout fraction and neither regime measure.
        self.m.loc[38, ['low', 'close']] = 137.
        self.m.loc[39, 'high'] = 149.
        changed = panel(self.d, self.m, self.h)
        np.testing.assert_allclose(changed.loc[13], [14/16, 17/8, .1, 16/17])

    def test_h4_boundary_and_incomplete_block(self):
        # Exactly at 08:00 the 04:00 block becomes available.
        d = self.d.assign(entry=self.d.entry-7200, boundary=131.)
        np.testing.assert_allclose(panel(d, self.m, self.h).loc[13], [1, 1, .5, 16/17])
        self.h.loc[7, 'tick_volume'] += 1
        with self.assertRaisesRegex(ValueError, 'disagree'):
            panel(d, self.m, self.h)
        before = d.assign(entry=d.entry-900, boundary=130.)
        np.testing.assert_allclose(panel(before, self.m, self.h).loc[13], [1, 1, .5, 16/17])

    def test_missing_bars_bad_grid_and_disagreement(self):
        extra = self.h.iloc[[4]].assign(time=self.h.time.iloc[4] + pd.Timedelta('5min'))
        for m, h in [(self.m.drop(16), self.h), (self.m.drop(37), self.h),
                     (self.m, self.h.drop(5)), (self.m, self.h.iloc[::-1]),
                     (self.m, pd.concat([self.h, extra]).sort_values('time')),
                     (pd.concat([self.m, self.m.tail(1)]), self.h)]:
            with self.assertRaises(ValueError):
                panel(self.d, m, h)
        for field in ['open', 'high', 'low', 'close', 'tick_volume']:
            h = self.h.copy()
            h.loc[5, field] += -1 if field == 'low' else 1
            with self.assertRaisesRegex(ValueError, 'disagree'):
                panel(self.d, self.m, h)

    def test_invalid_prices_and_candidates(self):
        for d in [self.d.assign(sign=0), self.d.assign(boundary=np.nan),
                  self.d.assign(boundary=140.), self.d.assign(entry=self.d.entry+1)]:
            with self.assertRaises(ValueError):
                panel(d, self.m, self.h)
        for m in [self.m.assign(high=self.m.low), self.m.assign(close=np.inf),
                  self.m.assign(open=1., low=1., high=2., close=2.)]:
            with self.assertRaises(ValueError):
                panel(self.d, m, self.h)

    def test_archive_and_truncated_histories(self):
        d, m, h = study.inputs()
        candidates = d[['entry', 'sign', 'boundary']]
        features = panel(candidates, m, h)
        self.assertEqual(features.shape, (610, 4))
        self.assertTrue(features.index.equals(candidates.index))
        self.assertTrue(np.isfinite(features.to_numpy()).all())
        self.assertTrue(features.efficiency_16.between(0, 1).all())
        self.assertTrue(features.h4_body.between(-1, 1).all())
        self.assertTrue((features[['break_fraction', 'compression_4_16']] > 0).all().all())
        for i in (0, 303, 456, 609):
            entry = pd.to_datetime(candidates.entry.iloc[i], unit='s')
            actual = panel(candidates.iloc[[i]], m[m.time < entry],
                           h[h.time < entry.floor('h')])
            pd.testing.assert_frame_equal(actual, features.iloc[[i]], check_exact=True)


if __name__ == '__main__':
    unittest.main()
