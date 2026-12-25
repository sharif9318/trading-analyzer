"""Synthetic repricing checks and the matched 2024–25 candle comparison."""
import json
import unittest

import spread_sensitivity as spread
from spread_sensitivity import np, pd


class RepricingTests(unittest.TestCase):
    def setUp(self):
        times = pd.date_range('2024-04-02 09:00', periods=20, freq='15min')
        self.bars = pd.DataFrame(dict(time=times, open=100., high=100.6, low=99.8,
                                      close=100.6, spread=.2))
        self.entry = pd.DataFrame(dict(entry=[times[0].value//10**9], i=[0], sign=[1],
                                       boundary=[99.], atr14=[1.]))

    def test_long_reprices_entry_and_initial_risk(self):
        self.bars.loc[0, 'high'] = 101.6
        proxy = spread.replay(self.entry, self.bars)
        zero = spread.replay(self.entry, self.bars.assign(spread=0.))
        self.assertEqual((proxy.outcome.item(), zero.outcome.item()), ('timeout', 'target'))
        self.assertAlmostEqual(proxy.r_low.item(), .4/1.2)
        self.assertAlmostEqual(proxy.risk_pips.item(), 12000.)
        self.assertAlmostEqual(zero.risk_pips.item(), 10000.)
        self.assertEqual(spread.compare(proxy, zero)['risk_changed'], 1)

    def test_short_reprices_exit_ask_and_keeps_bid_risk(self):
        entry = self.entry.assign(sign=-1, boundary=101.)
        self.bars.loc[19, ['low', 'spread']] = [98.4, .3]
        proxy = spread.replay(entry, self.bars)
        zero = spread.replay(entry, self.bars.assign(spread=0.))
        self.assertEqual((proxy.outcome.item(), zero.outcome.item()), ('timeout', 'target'))
        self.assertAlmostEqual(proxy.r_low.item(), -.9)
        self.assertEqual(spread.compare(proxy, zero)['risk_changed'], 0)
        self.bars.loc[3, ['open', 'high']] = [102., 102.]
        gap = spread.replay(entry, self.bars)
        self.assertEqual(gap.exit_bar.item(), 4)
        self.assertAlmostEqual(gap.r_low.item(), -2.2)

    def test_bounds_do_not_presume_shared_intrabar_order(self):
        self.bars.loc[0, ['low', 'high']] = [97., 104.]
        a = spread.replay(self.entry, self.bars)
        b = spread.replay(self.entry, self.bars.assign(spread=0.))
        result = spread.compare(a, b)
        self.assertEqual(result['zero_minus_proxy']['targets'], [-1, 1])
        self.assertEqual(result['zero_minus_proxy']['net_R'], [-2.5, 2.5])
        self.assertEqual(result['proxy']['max_dd_005R'], [0., 1.05])
        with self.assertRaisesRegex(ValueError, 'Unmatched'):
            spread.compare(a, b.rename(index={0: 1}))

    def test_missing_bar_shift_or_invalid_spread_fails_closed(self):
        for bars in (self.bars.iloc[:-1], self.bars.assign(spread=-.01),
                     self.bars.assign(spread=np.nan), self.bars.iloc[::-1]):
            with self.assertRaises(ValueError):
                spread.replay(self.entry, bars)


class DevelopmentTests(unittest.TestCase):
    def test_archived_proxy_and_annual_reconciliation(self):
        result = spread.run()
        json.dumps(result, allow_nan=False)
        self.assertEqual(list(result['annual']), ['2024', '2025'])
        years = list(result['annual'].values())
        self.assertEqual([v['candidates'] for v in years], [157, 153])
        pool = result['pooled']
        self.assertEqual(pool['candidates'], 310)
        self.assertEqual(pool['risk_changed'], 97)
        self.assertEqual(pool['zero_minus_proxy']['targets'], [40, 52])
        for scenario, hits, ambiguous in [('proxy', 58, 8), ('zero_spread', 106, 4)]:
            card = pool[scenario]
            self.assertEqual((card['targets'], card['ambiguous']), (hits, ambiguous))
            self.assertEqual(sum(card[k] for k in ('targets', 'ambiguous', 'stops', 'timeouts')), 310)
            for key in ('net_R', 'net_005R'):
                totals = np.sum([y[scenario][key] for y in years], axis=0)
                np.testing.assert_allclose(card[key], totals, rtol=0, atol=1e-9)
            np.testing.assert_allclose(np.subtract(card['net_R'], card['net_005R']), 15.5)


if __name__ == '__main__':
    unittest.main()
