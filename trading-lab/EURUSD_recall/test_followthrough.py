"""Run with python3 -m unittest -v test_followthrough. No network or order calls."""
import json
import unittest

import followthrough as f
from followthrough import np, pd


class HalfRTests(unittest.TestCase):
    def test_exclude_unknown_half_R_order(self):
        np.testing.assert_array_equal(
            f.half_labels([.5, .10, .45, 0], [.5, .50, .75, .49]), [1, -1, -1, 0])
        with self.assertRaises(ValueError):
            f.half_labels([.5], [.40])

    def test_ambiguous_outside_selection_can_block_cutoff(self):
        scores = np.linspace(.95, .05, 10)
        outcomes = np.array(['target'] * 2 + ['stop'] * 7 + ['ambiguous'])
        best, grid = f.choose_cut(scores, outcomes)
        self.assertAlmostEqual(grid[0]['recall_low'], 2 / 3)
        self.assertEqual(best['cutoff'], 0.)
        self.assertEqual(best['selected'], 10)

    def test_cutoff_keeps_ties(self):
        best, _ = f.choose_cut(np.array([.9, .8, .8, .8, .1, .05]),
                               np.array(['target', 'target', 'stop', 'stop', 'stop', 'stop']))
        self.assertEqual(best['selected'], 4)
        self.assertEqual(best['cutoff'], .8)


class StudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.m, cls.h = f.inputs()
        cls.X = f.context(cls.d, cls.m, cls.h)
        cls.path = f.targets.replay_bars(cls.d, cls.m)

    def test_cutoff_invariant_to_evaluation_labels_and_features(self):
        opts, clf, *_ = f.fit_and_lock(self.d, self.X, self.path, 2026)
        d, X = self.d.copy(), self.X.copy()
        path = {k: v.copy() for k, v in self.path.items()}
        newer = d.year == 2026
        d.loc[newer, 'outcome'] = 'stop'
        d.loc[newer, 'exit_bar'] = 1
        path['outcome'][newer] = 'stop'
        path['mfe_low'][newer] = 0
        path['mfe_high'][newer] = 0
        X.loc[newer, :] = 0
        changed, new_clf, *_ = f.fit_and_lock(d, X, path, 2026)
        self.assertEqual(opts, changed)
        np.testing.assert_array_equal(clf[-1].coef_, new_clf[-1].coef_)
        np.testing.assert_array_equal(clf[-1].intercept_, new_clf[-1].intercept_)

    def test_entry_and_future_candle_changes_do_not_change_features(self):
        i = self.d.index[self.d.year == 2026][0]
        row = self.d.iloc[i]
        m, h = self.m.copy(), self.h.copy()
        m.loc[row.i:, ['open', 'close', 'high', 'low', 'spread', 'tick_volume']] *= 2
        h.loc[row.j + 1:, 'close'] *= 2
        subset = self.d.iloc[:i+1]
        X = f.context(subset, m, h)
        Z = f.targets.augmented(subset, m, X)
        old = f.targets.augmented(self.d, self.m, self.X)
        np.testing.assert_allclose(Z.iloc[i], old.iloc[i], atol=0, rtol=0)

    def test_results_and_replayed_quote_ledger(self):
        report = json.loads((f.OUT/'followthrough.json').read_text())
        frame = pd.read_csv(f.OUT/'followthrough.csv', float_precision='round_trip')
        np.testing.assert_array_equal(frame.entry_seconds, self.d.loc[self.d.year == 2026, 'entry'])
        self.assertTrue(frame.entry_seconds.is_unique)
        self.assertTrue(frame.score.between(0, 1).all())
        np.testing.assert_array_equal(frame['take'], (frame.rf2 == 1) & (frame.score >= frame.threshold))
        self.assertEqual(len(frame), 153)
        self.assertEqual(int(frame.rf2.sum()), 46)
        self.assertTrue(report['calibration']['winner']['recall_low'] >= f.MIN_RECALL)
        self.assertEqual(f.quote_summary(frame, f.INP/'targets46.csv'), report['quotes'])
        self.assertEqual(report['quotes']['rf2']['targets'], 14)
        self.assertAlmostEqual(report['quotes']['rf2']['baseline_R'], -11.)
        for row in report['quotes'].values():
            self.assertEqual(row['targets'] + row['stops'] + row['timeouts'], row['selected'])
            self.assertAlmostEqual(row['recall'], row['targets'] / 14)
            self.assertAlmostEqual(row['baseline_R'], 1.5 * row['targets'] - row['stops'])
            self.assertAlmostEqual(row['move_extra_005R'], row['move_R'] - .05 * row['selected'])


if __name__ == '__main__':
    unittest.main()
