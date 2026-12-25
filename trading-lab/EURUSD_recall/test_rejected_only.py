"""Offline checks of the historical gates, fit population and comparison."""
import unittest

import rejected_only as v
from rejected_only import np, pd, s


class ReconstructionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, m, h = s.inputs()
        cls.X = s.context(cls.d, m, h)
        cls.history = v.reconstruct(cls.d, cls.X)

    def test_both_boundaries_exclude_overlaps_and_late_labels(self):
        start, end = 100000, 200000
        d = pd.DataFrame({
            'entry': [1000, 2000, 3000, 4000, 82000, 120000, 125000, 182001],
            'known_by': [2000, 3000, 4000, start, 83000, 121000, end, 183000],
            'outcome': ['target', 'stop', 'ambiguous', 'target', 'stop',
                        'ambiguous', 'stop', 'target'],
        })
        fit, cal = v.partition(d, start, end)
        self.assertEqual(fit.tolist(), [0, 1])
        self.assertEqual(cal.tolist(), [5])

    def test_each_quarter_matches_separate_preceding_fit(self):
        self.assertEqual(len(self.history), 197)
        self.assertTrue(self.history.entry.is_unique)
        self.assertEqual(int((~self.history.rf2).sum()), 127)
        dates = pd.to_datetime(self.d.entry, unit='s').dt.to_period('Q')
        features = self.X[['breakout', 'h1_distance']].to_numpy()
        for name, rows in self.history.groupby('quarter'):
            q = pd.Period(name, freq='Q')
            prior = self.d.loc[(dates < q - 1) & self.d.outcome.ne('ambiguous')]
            cal = self.d.loc[dates == q - 1]
            self.assertLess((prior.entry + 18000).max(), v.seconds(q-1))
            self.assertLess((cal.entry + 18000).max(), v.seconds(q))
            forest = s.RandomForestClassifier(n_estimators=300, max_depth=2,
                min_samples_leaf=8, max_features=1, random_state=42, n_jobs=1)
            forest.fit(features[prior.index], prior.outcome.eq('target').astype(int))
            calibration = forest.predict_proba(features[cal.index])[:, 1]
            cutoff = sorted(calibration, reverse=True)[(len(calibration)-1)//3]
            scores = forest.predict_proba(features[rows.index])[:, 1]
            np.testing.assert_allclose(rows.rf2_score, scores, atol=1e-12, rtol=0)
            np.testing.assert_array_equal(rows.rf2, scores >= cutoff)
            self.assertTrue(rows.rf2_cut.eq(cutoff).all())

    def test_same_quarter_outcomes_and_later_bars_do_not_define_gate(self):
        quarter = pd.Period('2024Q2', freq='Q')
        d, X = self.d.copy(), self.X.copy()
        d.loc[d.entry >= v.seconds(quarter-1), ['outcome', 'exit_bar']] = ['target', 1]
        X.loc[d.entry >= v.seconds(quarter+1), :] = 123.
        replay = v.score_quarter(d, X, quarter)
        pd.testing.assert_frame_equal(replay, self.history[self.history.quarter == str(quarter)])

    def test_specialist_uses_only_earlier_rejects_and_no_later_labels(self):
        model, meta = v.fit_specialist(self.d, self.X, self.history, 2026)
        rows = self.history.index[~self.history.rf2]
        train = rows[self.d.loc[rows, 'outcome'].ne('ambiguous')]
        self.assertEqual((meta['fitted'], meta['positives'], meta['excluded']), (125, 16, 2))
        self.assertEqual((meta['calibration_rejects'], meta['calibration_selected']), (102, 11))
        np.testing.assert_allclose(model[0].mean_, self.X.loc[train, v.base.FEATURES].mean())
        fake, X = self.d.copy(), self.X.copy()
        fake.loc[fake.year >= 2025, ['outcome', 'exit_bar']] = ['stop', 1]
        X.loc[fake.year == 2026, :] = 0.
        other, changed = v.fit_specialist(fake, X, self.history, 2026)
        self.assertEqual(meta, changed)
        np.testing.assert_array_equal(model[-1].coef_, other[-1].coef_)
        with self.assertRaisesRegex(ValueError, 'rejection group changed'):
            v.locked_decisions(self.d, self.X, self.history.assign(rf2=True), 2026)

    def test_earlier_fit_and_unchanged_agreement(self):
        picks, meta, saved = v.locked_decisions(self.d, self.X, self.history, 2025)
        self.assertEqual(meta['fitted'], 27)
        self.assertEqual(meta['calibration_rejects'], 104)
        self.assertEqual(len(picks), 153)
        np.testing.assert_array_equal(picks.agreement, saved.agreement)
        self.assertFalse((picks.recovery & picks.rf2).any())
        self.assertTrue(picks.recovery_score.between(0, 1).all())
        self.assertTrue((picks.combined == (picks.agreement | picks.recovery)).all())
        self.assertTrue((picks.v1_combined == (picks.agreement | picks.v1_recovery)).all())
        fake = self.d.copy()
        fake.loc[self.history.index[self.history.quarter == '2023Q4'], 'outcome'] = 'stop'
        model, status = v.fit_specialist(fake, self.X, self.history, 2025)
        self.assertIsNone(model)
        self.assertIn('unavailable', status)


if __name__ == '__main__':
    unittest.main()
