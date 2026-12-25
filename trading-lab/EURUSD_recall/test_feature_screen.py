"""Timing, controls, ambiguity and archived development scorecard checks."""
import unittest

import feature_screen as screen
from feature_screen import np, pd, s


class FeatureScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.frame = screen.run()
        cls.d, cls.x, _ = screen.development_data()

    def test_development_dates_and_no_silent_label_changes(self):
        sample = self.d.loc[self.d.year >= 2024]
        self.assertEqual(set(sample.year), {2024, 2025})
        self.assertEqual(len(self.frame), 310)
        self.assertEqual(self.frame.quarter.nunique(), 8)
        for key in ['entry', 'outcome', 'r_low', 'r_high']:
            np.testing.assert_array_equal(self.frame[key], sample[key])
        with self.assertRaisesRegex(ValueError, 'Outside'):
            screen.fold(self.d, self.x, pd.Period('2026Q1'))

    def test_calibration_and_scored_labels_cannot_change_decisions(self):
        q = pd.Period('2024Q4')
        replaced = self.d.copy()
        replaced.loc[replaced.entry >= screen.seconds(q-1), 'outcome'] = 'stop'
        x = self.x.copy()
        x.loc[replaced.entry >= screen.seconds(q+1), :] = np.nan
        fresh = screen.fold(replaced, x, q)
        expected = self.frame.loc[self.frame.quarter == str(q), fresh.columns]
        pd.testing.assert_frame_equal(fresh, expected, check_exact=True)
        with self.assertRaisesRegex(ValueError, 'order'):
            screen.fold(replaced, x.iloc[::-1], q)

    def test_control_reproduces_original_agreement_and_cuts(self):
        q = pd.Period('2025Q2')
        fold = self.frame.loc[self.frame.quarter == str(q)]
        fit, cal = screen.partition(self.d, screen.seconds(q-1), screen.seconds(q))
        scores = s.score_models(self.x[s.FEATURES], fit, self.d.iloc[fit], cal)
        rf, lr = scores['RF2'], scores['logistic']
        passed = rf >= s.threshold(rf, cal, 1/3)
        baseline = passed & (lr >= s.threshold(lr, cal, 1/3))
        np.testing.assert_array_equal(fold.agreement, baseline[fold.index])
        rejects = cal[~passed[cal]]
        cut = sorted(lr[rejects], reverse=True)[(len(rejects)-1)//10]
        np.testing.assert_allclose(fold.control_cut, cut, atol=1e-12, rtol=0)
        for name in screen.ARMS:
            add, score = self.frame[name+'_add'], self.frame[name+'_score']
            self.assertTrue(score.between(0, 1).all())
            self.assertTrue(add.equals(~self.frame.rf2 & (score >= self.frame[name+'_cut'])))
            self.assertTrue(self.frame[name].equals(self.frame.agreement | add))

    def test_pairs_only_within_folds_and_ties_are_half(self):
        sample = pd.DataFrame(dict(
            quarter=['a', 'a', 'a', 'b', 'b', 'c', 'c'],
            outcome=['target', 'stop', 'timeout', 'target', 'ambiguous', 'target', 'stop'],
            rf2=[False]*6 + [True], control_score=[.2, .2, .1, .4, .6, .6, .7],
            augmented_score=[.3, .4, .5, .1, .2, .4, .6]))
        result = screen.rank_rejects(sample)
        self.assertEqual((result['pairs'], result['contributing_quarters']), (2, 1))
        self.assertEqual(result['auc'], dict(control=.75, augmented=0.))

    def test_development_totals_and_ambiguity(self):
        report = self.report
        self.assertEqual((report['clear_hits'], report['ambiguous']), (58, 8))
        self.assertEqual(report['rank']['pairs'], 603)
        self.assertEqual(report['rank']['rejected'], 199)
        self.assertFalse(report['advance'])
        for key, n, wins in [('agreement', 44, 15), ('control_add', 28, 2),
                             ('augmented_add', 31, 4), ('augmented', 75, 19)]:
            card = report['cards'][key]
            self.assertEqual((card['selected'], card['targets'], card['ambiguous']), (n, wins, 0))
            self.assertAlmostEqual(card['recall_low'], wins/66)
            self.assertAlmostEqual(card['recall_high'], wins/58)
        self.assertAlmostEqual(report['cards']['augmented_add']['low']['net_R'], -22.55)
        self.assertAlmostEqual(report['cards']['augmented']['low']['max_dd_R'], 30.80824523358)
        sample = self.frame.copy()
        sample.loc[sample.outcome == 'ambiguous', 'augmented'] = True
        card = screen.card(sample, 'augmented')
        self.assertEqual(card['ambiguous'], 8)
        self.assertGreater(card['high']['net_R'], card['low']['net_R'])

    def test_zero_recall_is_a_failure_and_unknown_labels_are_rejected(self):
        sample = self.frame.copy()
        sample.loc[sample.augmented, 'outcome'] = 'stop'
        result = screen.summarize(sample)
        self.assertFalse(result['advance'])
        self.assertEqual(result['cards']['augmented']['recall_high'], 0)
        sample.iloc[0, sample.columns.get_loc('outcome')] = 'unknown'
        with self.assertRaisesRegex(ValueError, 'target pool'):
            screen.summarize(sample)


if __name__ == '__main__':
    unittest.main()
