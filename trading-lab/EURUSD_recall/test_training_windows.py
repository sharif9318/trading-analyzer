"""Window boundaries, shared ambiguous outcomes and frozen decision checks."""
import unittest
from unittest.mock import patch

import training_windows as w
from training_windows import c, history, np, pd


class PartitionTests(unittest.TestCase):
    def test_quarterly_calendar_offsets_purge_and_omissions(self):
        # April 2025 refit, April 2024 calibration start, April 2023 fit start.
        times = pd.to_datetime(['2023-03-31', '2023-04-01', '2024-02-29',
                                '2024-03-31 19:00', '2024-04-01', '2025-03-29',
                                '2025-04-01', '2025-06-30', '2025-07-01'], format='mixed')
        entry = times.as_unit('s').asi8
        d = pd.DataFrame(dict(entry=entry, year=times.year, known_by=entry+900))
        d.loc[5, 'known_by'] = entry[6]
        period = pd.Period('2025Q2')
        with patch.object(c, 'score_partition', return_value=(pd.DataFrame(), {})) as spy:
            _, meta = w.fold(d, d, d, period, 'rolling_12')
        self.assertEqual(meta['omitted_older'], 1)
        panel, _, _, _, indices = spy.call_args.args
        actual = [panel.entry.iloc[ids].tolist() for ids in indices]
        self.assertEqual(actual, [entry[[1, 2]].tolist(), [entry[4]], entry[[6, 7]].tolist()])
        with self.assertRaisesRegex(ValueError, 'partition indices'):
            c.score_partition(panel, panel, panel, 2025, (indices[0], indices[0], indices[2]))

    def test_reject_incomplete_window_future_and_misalignment(self):
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            w.fold(None, None, None, w.ANNUAL[0], 'rolling_24')
        for period in (pd.Period('2024Q1'), pd.Period('2026Q1'), pd.Period('2027')):
            with self.assertRaisesRegex(ValueError, 'schedule'):
                w.windows(period)
        with self.assertRaisesRegex(ValueError, 'Unknown history'):
            history.join_history(None, end=pd.Timestamp('2027-01-01'))
        d = pd.DataFrame(dict(entry=[1, 2], known_by=[2, 3]))
        for bad in (d.iloc[::-1], d.assign(known_by=w.END)):
            with self.assertRaisesRegex(ValueError, 'development'):
                w.fold(bad, d, d, w.ANNUAL[1], 'expanding')


class PairedTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame(dict(
            entry=[1, 2, 3, 4, 5], quarter=['Q1', 'Q1', 'Q2', 'Q2', 'Q2'],
            outcome=['target', 'ambiguous', 'stop', 'timeout', 'ambiguous'],
            r_low=[1.5, -1., -1.2, .25, -1.], r_high=[1.5, 1.5, -1.2, .25, 1.5],
            risk_pips=[2., 4., 5., 1., 2.],
            expanding_rf2=[True, True, True, False, True],
            rolling_12_rf2=[True, True, False, True, True],
            expanding=[True, True, True, False, False],
            rolling_12=[True, True, False, False, False]))

    def test_shared_ambiguity_cancels_in_net_and_recall(self):
        diff = w.paired(self.rows, 'rolling_12')
        self.assertEqual(diff['scenarios'], 4)
        np.testing.assert_allclose(diff['precision_pp'], [100/6, 100/3])
        self.assertEqual(diff['recall_pp'], [0., 0.])
        np.testing.assert_allclose(diff['net_005R'], [1.25, 1.25])
        np.testing.assert_allclose(diff['net_half_pip'], [1.30, 1.30])
        self.assertEqual(diff['net_005R_without_quarter']['Q2'], [0., 0.])
        self.assertEqual(diff['changes']['retained']['ambiguous'], 1)

    def test_only_one_policy_selects_uncertain_entry(self):
        self.rows.loc[4, 'rolling_12'] = True
        diff = w.paired(self.rows, 'rolling_12')
        np.testing.assert_allclose(diff['precision_pp'], [0., 100/3])
        self.assertEqual(diff['recall_pp'], [0., 50.])
        np.testing.assert_allclose(diff['net_005R'], [.2, 2.7])
        checks = w.criteria(w.report(self.rows, ('expanding', 'rolling_12')))
        self.assertFalse(checks['precision'] or checks['recall'] or checks['sample'])

    def test_no_uncertainty_and_unknown_outcomes(self):
        clear = self.rows.loc[self.rows.outcome != 'ambiguous']
        result = w.paired(clear, 'rolling_12')
        self.assertEqual(result['scenarios'], 1)
        self.assertEqual(result['precision_pp'], [50., 50.])
        with self.assertRaisesRegex(ValueError, 'scorecard'):
            w.report(clear.assign(outcome='unknown'), ('expanding', 'rolling_12'))


@unittest.skipUnless(len(list((c.s.ROOT.parent/'private').glob('earlier-history-*/raw'))) == 1,
                     'Requires the private 2021–22 batch')
class DevelopmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.x, cls.labels, cls.calendar = history.load(
            history.saved_batch(), end=history.DEVELOPMENT_END)
        cls.scores, cls.folds = w.predictions(cls.d, cls.x, cls.labels)

    def test_development_only_and_full_training_windows(self):
        self.assertEqual(len(self.d), 749)
        self.assertEqual(len(self.calendar['archive_grid_dates']), 14)
        self.assertTrue((self.d.known_by < w.END).all() and (self.scores.entry < w.END).all())
        self.assertEqual(len(self.folds), 26)
        self.assertEqual([row['training'] for row in self.folds[:5]], [283, 156, 427, 144, 300])
        self.assertEqual([row['omitted_older'] for row in self.folds[:5]], [0, 133, 0, 292, 133])
        self.assertFalse(any(row['purged'] for row in self.folds))
        self.assertFalse(self.scores.fused_gate_changed.any())
        for period in w.ANNUAL + w.QUARTERLY:
            group = self.scores.loc[self.scores.period == str(period)]
            base = group.loc[group.window == 'expanding']
            for _, rows in group.groupby('window'):
                np.testing.assert_array_equal(rows.entry, base.entry)
                np.testing.assert_array_equal(rows.role, base.role)
                for model in ('rf', 'lr'):
                    values = rows.loc[rows.role == 'calibration', model+'_score']
                    cut = sorted(values, reverse=True)[(len(values)-1)//3]
                    self.assertTrue(rows[model+'_cut'].eq(cut).all())

    def test_ignored_older_rows_and_later_outcomes_cannot_affect_fit(self):
        labels, x = self.labels.copy(), self.x.copy()
        labels.loc[self.d.year != 2023, 'outcome'] = 'unavailable'
        x.loc[self.d.year < 2023, :] = np.nan
        rows, _ = w.fold(self.d, x, labels, w.ANNUAL[1], 'rolling_12')
        ref = self.scores.loc[(self.scores.period == '2025') & (self.scores.window == 'rolling_12')]
        pd.testing.assert_frame_equal(rows.reset_index(drop=True), ref.reset_index(drop=True),
                                      check_exact=True)

    def test_matched_pools_skips_and_decision(self):
        names = w.windows(w.ANNUAL[0])
        panel = w.matched(self.d, self.labels, self.scores, w.ANNUAL, names)
        self.assertEqual(len(panel), 310)
        self.assertEqual(len(w.matched(self.d, self.labels, self.scores, w.QUARTERLY, w.MONTHS)), 271)
        primary = w.report(panel, names)
        self.assertEqual(primary['paired_vs_expanding']['rolling_12']['scenarios'], 256)
        self.assertEqual([primary['rules'][k]['selected'] for k in names], [61, 49])
        self.assertEqual(w.criteria(primary), dict(sample=True, precision=True, recall=False,
                                                  positive_R=False, positive_pips=False, drawdown=True))
        dropped = self.scores.loc[~((self.scores.period == '2024') &
                                    (self.scores.role == 'test') & ~self.scores.agreement)]
        with self.assertRaisesRegex(ValueError, 'Unmatched'):
            w.matched(self.d, self.labels, dropped, w.ANNUAL, names)


if __name__ == '__main__':
    unittest.main()
