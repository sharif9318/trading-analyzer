"""Pre-entry timing, partial quote coverage, costs and mix calculations."""
from dataclasses import replace
import json
import unittest

import loss_diagnostic as audit
from loss_diagnostic import history, quotes, np, pd, s


class LossTests(unittest.TestCase):
    def setUp(self):
        self.dev = pd.DataFrame(dict(
            entry=[1, 2, 3, 4, 5], sign=[1, -1, 1, 1, -1],
            quarter=['2024Q1', '2024Q1', '2024Q2', '2024Q2', '2024Q3'],
            est_fraction=.3, atr_pips=4.))
        self.quotes = [
            quotes.Quote(1, 1, 1, 10, 4., 'target', 1.5),
            quotes.Quote(2, -1, 10, 25, 2., 'stop', -1.25),
            quotes.Quote(4, 1, 50, 5, 5., 'timeout', -.2)]

    def test_unknown_inside_and_outside_group_and_actual_marks(self):
        panel = audit.attach(self.dev, self.quotes)
        self.assertEqual(panel.outcome.isna().tolist(), [False, False, True, False, True])
        result = audit.profile(panel, panel.entry <= 3)
        self.assertEqual(result['hit_rate'], [1/3, 2/3])
        self.assertEqual(result['winner_share'], [.5, 1.])
        self.assertEqual(result['represented_quarters'], 1)
        self.assertEqual(result['positive_quarters'], 1)
        cash = result['checked_returns']
        self.assertEqual(cash['first_stops'], 1)
        self.assertAlmostEqual(cash['stop_overshoot_R'], .25)
        self.assertAlmostEqual(cash['net_R'], .15)
        self.assertAlmostEqual(cash['upper_net_R'], 1.6)
        self.assertAlmostEqual(cash['half_pip_R'], .25-.5/4-.5/2)
        self.assertAlmostEqual(cash['max_dd_R'], 1.3)
        self.assertAlmostEqual(audit.economics(panel)['net_R'], -.1)
        self.assertIsNone(audit.profile(panel, panel.entry == 5)['checked_returns']['per_checked_R'])
        self.assertIsNone(audit.profile(panel, panel.entry > 10)['hit_rate_minus_rest_pp'])

    def test_misalignment_and_impossible_quotes(self):
        bad = [[], self.quotes[::-1], self.quotes+[self.quotes[0]]]
        for values in (dict(side=-1), dict(entry=10), dict(risk_pips=0),
                       dict(spread_points=41), dict(gross=np.inf), dict(outcome='unknown')):
            bad.append([replace(self.quotes[0], **values)])
        for sample in bad:
            with self.assertRaises(ValueError):
                audit.attach(self.dev, sample)
        data = audit.attach(self.dev, self.quotes)
        for i, invalid in [(0, 2.), (1, -.5), (3, 1.5)]:
            bad = data.copy()
            bad.loc[i, 'gross'] = invalid
            with self.assertRaisesRegex(ValueError, 'payout'):
                audit.economics(bad)

    def test_cuts_precede_development_and_ties_go_lower(self):
        panel = pd.DataFrame(dict(year=[2023]*439+[2024]*157+[2025]*153,
                                  entry=np.arange(749)))
        for key in audit.MEASURES:
            panel[key] = np.arange(1, 750, dtype=float)
            panel.loc[439:441, key] = [147., 293., 294.]
        dev, cuts = audit.partition(panel)
        self.assertEqual(cuts['atr_pips'], [147., 293.])
        self.assertEqual(dev.atr_pips_group[:3].tolist(), ['low', 'middle', 'high'])
        panel.loc[442:, 'atr_pips'] = .01
        self.assertEqual(cuts, audit.partition(panel)[1])
        with self.assertRaises(ValueError):
            audit.partition(panel.assign(year=2026))

    def test_symmetric_decomposition(self):
        before = [dict(checked=30, targets=9), dict(checked=10, targets=1)]
        after = [dict(checked=10, targets=5), dict(checked=30, targets=6)]
        change = audit.shift([before, after])
        self.assertAlmostEqual(change['mix_pp'], -12.5)
        self.assertAlmostEqual(change['within_pp'], 15)
        self.assertAlmostEqual(sum(change.values()), 2.5)
        self.assertIsNone(audit.shift([before, [dict(checked=0, targets=0), after[1]]]))


@unittest.skipUnless(len(list((s.ROOT.parent/'private').glob('earlier-history-*/raw'))) == 1,
                     'Requires the saved 2021–22 batch')
class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        end = history.DEVELOPMENT_END
        archive, cls.m, cls.h, _ = history.join_history(history.saved_batch(), end)
        cls.d, _, _ = history.candidates(archive, cls.m, cls.h, end)
        cls.panel = audit.features(cls.d, cls.m, cls.h)

    def test_no_entry_or_future_candles(self):
        for pos in (0, 438, 439, 596, 748):
            row = self.d.iloc[[pos]].reset_index(drop=True)
            frozen = audit.features(row, self.m.iloc[:row.i.item()],
                                    self.h.loc[self.h.time <= row.last_input_h1.item()])
            pd.testing.assert_frame_equal(frozen, self.panel.iloc[[pos]].reset_index(drop=True),
                                          check_exact=True)
        with self.assertRaisesRegex(ValueError, 'timing'):
            audit.features(self.d.assign(i=self.d.i+1), self.m, self.h)

    def test_all_groups_partition_same_pool_and_reconcile(self):
        dev, cuts = audit.partition(self.panel)
        dev['expanding'] = dev.entry.mod(1800).eq(0)
        dev['rolling_12'] = dev.entry.mod(1800).ne(0)
        test = [quotes.Quote(row.entry, row.sign, 1, 10, 5., 'target' if i%5 == 0 else 'stop',
                             1.5 if i%5 == 0 else -1.1)
                for i, row in enumerate(dev.itertuples()) if i not in (11, 243)]
        report = audit.summarize(audit.attach(dev, test))
        json.dumps(report, allow_nan=False)
        page = audit.render(dict(report, cutoffs=cuts))
        self.assertEqual(page.count('<section id='), 3)
        self.assertEqual(page.count('<tr class="group">'), 3*len(audit.LEVELS))
        self.assertNotIn('<script', page)
        self.assertNotIn('https://', page)
        self.assertNotIn(str(dev.entry.iloc[0]), page)
        annual = [report['overall'][year] for year in ('2024', '2025')]
        change = 100*(annual[1]['targets']/annual[1]['checked']-annual[0]['targets']/annual[0]['checked'])
        for factor, groups in report['groups'].items():
            cards = [x['pooled'] for x in groups.values()]
            self.assertEqual(sum(x['n'] for x in cards), 310)
            self.assertEqual(sum(x['unknown'] for x in cards), 2)
            self.assertAlmostEqual(sum(x['checked_returns']['net_R'] for x in cards),
                                   report['overall']['pooled']['checked_returns']['net_R'])
            self.assertAlmostEqual(sum(report['checked_rate_change'][factor].values()), change)


if __name__ == '__main__':
    unittest.main()
