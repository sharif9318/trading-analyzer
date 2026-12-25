"""Closed-bar timing, independent price arithmetic and full-pool recall checks."""
import unittest

from entry_retest import decide, price, run, summarize, np, pd, screen
from verify import reference


class TimingTests(unittest.TestCase):
    def setUp(self):
        time = pd.date_range('2024-02-02 09:00', periods=22, freq='15min')
        self.bars = pd.DataFrame(dict(time=time, open=101., high=102., low=100.,
                                      close=101., spread=.2))
        self.signal = pd.DataFrame(dict(entry=[time[1].value//10**9], i=[1], sign=[1],
                                        boundary=[100.], atr14=[4.]))

    def test_exact_touch_and_strict_side_for_long_and_short(self):
        for side in (1, -1):
            signals = self.signal.assign(sign=side, boundary=101.-side)
            bars = self.bars.iloc[:2].copy()
            self.assertTrue(decide(signals, bars).retest.item())
            bars.loc[1, 'low' if side > 0 else 'high'] = 101.
            self.assertTrue(decide(signals, bars).outside_no_touch.item())
            bars = self.bars.iloc[:2].copy()
            bars.loc[1, 'close'] = signals.boundary.item()
            self.assertTrue(decide(signals, bars).failed_close.item())

    def test_observation_extremes_do_not_count_as_trade_hits(self):
        bars = self.bars.copy()
        bars.loc[1, ['high', 'low']] = [111., 91.]
        delayed = decide(self.signal, bars.iloc[:2])
        self.assertAlmostEqual(delayed.atr14.item(), 4+16/14)
        self.assertEqual(delayed.entry.item(), self.signal.entry.item()+900)
        self.assertEqual(price(delayed, bars).outcome.item(), 'timeout')
        bars.loc[21, 'high'] = 115.
        pd.testing.assert_frame_equal(delayed, decide(self.signal, bars))
        result = price(delayed, bars)
        self.assertEqual((result.outcome.item(), result.exit_bar.item()), ('target', 20))

    def test_spread_gap_and_same_candle_bounds(self):
        delayed = decide(self.signal, self.bars)
        bars = self.bars.copy()
        bars.loc[2, ['open', 'high', 'low', 'close']] = [106., 118., 99., 106.]
        trade = price(delayed, bars)
        self.assertAlmostEqual(trade.risk_pips.item(), 62000.)
        self.assertEqual(trade.outcome.item(), 'ambiguous')
        self.assertEqual((trade.r_low.item(), trade.r_high.item()), (-1., 1.5))
        bars.loc[2, ['open', 'low']] = [106., 105.]
        bars.loc[2, 'high'] = 108.
        bars.loc[3, ['open', 'low']] = [98., 96.]
        self.assertLess(price(delayed, bars).r_low.item(), -1)

    def test_missing_or_corrupt_windows_stop_the_run(self):
        delayed = decide(self.signal, self.bars)
        for changed in (self.bars.iloc[:-1], self.bars.assign(spread=-1.),
                        self.bars.assign(high=np.nan), self.bars.iloc[::-1]):
            with self.assertRaises(ValueError):
                price(delayed, changed)
        with self.assertRaisesRegex(ValueError, 'quarter'):
            shift = pd.Timestamp('2024-03-31 23:00')-self.bars.time.iloc[2]
            price(delayed.assign(entry=delayed.entry+int(shift.total_seconds())),
                  self.bars.assign(time=self.bars.time+shift))


class DevelopmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.ledger = run()

    def test_all_delayed_labels_from_independent_price_calculations(self):
        d, _, m = screen.development_data()
        bars = list(m.itertuples())
        for row in self.ledger.itertuples():
            signal = d.loc[row.Index]
            self.assertEqual(row.i, signal.i+1)
            previous, obs = bars[row.i-2:row.i]
            tr = max(obs.high-obs.low, abs(obs.high-previous.close), abs(obs.low-previous.close))
            atr = (13*signal.atr14+tr)/14
            opening = bars[row.i]
            entry = opening.open + (opening.spread if signal.sign == 1 else 0.)
            risk = max(.75*atr, signal.sign*(entry-signal.boundary))
            self.assertAlmostEqual(row.risk_pips, risk*10000)
            outcome, bar, low = reference(bars[row.i:row.i+20], signal.sign, entry, risk, 1.5)
            self.assertEqual((outcome, bar), (row.outcome, row.exit_bar))
            self.assertAlmostEqual(low, row.r_low)
            self.assertAlmostEqual(1.5 if outcome == 'ambiguous' else low, row.r_high)

    def test_masks_bounds_costs_and_decision(self):
        self.assertEqual(self.ledger.quarter.nunique(), 8)
        self.assertEqual(len(self.ledger), 310)
        report = self.report
        self.assertEqual(report['original_pool'], dict(clear_targets=58, ambiguous=8))
        self.assertEqual(report['delayed_pool'], dict(clear_targets=68, ambiguous=5))
        self.assertEqual(report['delayed_agreement']['targets'], 16)
        test = report['retest']
        self.assertEqual((test['selected'], test['targets'], test['ambiguous']), (72, 20, 4))
        self.assertAlmostEqual(test['recall_low'], 20/69)
        self.assertAlmostEqual(test['recall_high'], 24/72)
        self.assertAlmostEqual(test['high']['extra_005R']['net_R'], -13.203099730458)
        taken = self.ledger[self.ledger.retest]
        self.assertAlmostEqual(test['low']['extra_half_pip']['net_R'],
                               taken.r_low.sum()-.5*(1/taken.risk_pips).sum())
        self.assertTrue(report['criteria']['recall'])
        self.assertFalse(report['criteria']['precision'])
        self.assertFalse(report['advance'])

    def test_quarter_sensitivity_uses_identical_agreement_entries(self):
        check = self.report['agreement_timing']
        self.assertEqual(check['targets_gained'] + check['targets_retained'], 16)
        self.assertEqual(check['targets_lost'] + check['targets_retained'], 15)
        taken = self.ledger.loc[self.ledger.agreement]
        subsets = [sum(taken.loc[taken.quarter != q, 'r_low']-.05)
                   for q in self.ledger.quarter.unique()]
        np.testing.assert_allclose(check['leave_one_quarter_out_low_R'], [min(subsets), max(subsets)])
        self.assertEqual(check['positive_subsets'], sum(v > 0 for v in subsets))

    def test_reordered_controls_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'Misaligned'):
            summarize(self.ledger.iloc[::-1], self.ledger)


if __name__ == '__main__':
    unittest.main()
