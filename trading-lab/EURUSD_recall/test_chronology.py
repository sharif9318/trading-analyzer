"""Chronological separation and benchmark checks. No running terminal required."""
import unittest

import chronology as c
from chronology import np, pd, s, history


class SplitTests(unittest.TestCase):
    def test_archived_holiday_close_excludes_boundary_bar(self):
        _, m, h = s.inputs()
        # A label at 20:00 is present on these two 2024 dates. A full
        # five-hour horizon may end there, but may not consume that bar.
        entries = pd.to_datetime(['2024-12-24 15:00', '2024-12-31 15:00'])
        self.assertEqual(len(history.archive_calendar(m, h, entries)), 16)
        with self.assertRaisesRegex(ValueError, 'outside an archived session'):
            history.archive_calendar(m, h, entries + pd.Timedelta(minutes=15))
        with self.assertRaisesRegex(ValueError, 'holiday grid changed'):
            history.archive_calendar(m, h.loc[h.time != pd.Timestamp('2024-12-24 20:00')], entries)

    def test_label_and_window_purges_are_strict(self):
        dt = pd.to_datetime(['2021-02-10', '2021-12-30', '2021-12-31 19:00',
                             '2022-01-03', '2022-12-29', '2022-12-31 19:00',
                             '2023-01-03'], format='mixed')
        entry = dt.as_unit('s').asi8
        d = pd.DataFrame(dict(entry=entry, year=dt.year, known_by=entry+900))
        d.loc[[1, 4], 'known_by'] = pd.to_datetime(['2022-01-01', '2023-01-01']).as_unit('s').asi8
        fit, cal, test = c.split(d, 2023)
        self.assertEqual((fit.tolist(), cal.tolist(), test.tolist()), ([0], [3], [6]))
        for invalid in [d.iloc[::-1], d.assign(year=2024), d.assign(known_by=d.entry)]:
            with self.assertRaisesRegex(ValueError, 'reserved'):
                c.split(invalid, 2023)
        with self.assertRaisesRegex(ValueError, 'locked'):
            c.split(d, 2027)
        future = pd.Timestamp('2027-01-01').value//10**9
        d.loc[len(d)] = [future, 2027, future+18000]
        with self.assertRaisesRegex(ValueError, 'reserved'):
            c.split(d, 2023)

    def test_costs_bounds_and_full_population_recall(self):
        rows = pd.DataFrame(dict(
            entry=[1, 2, 3, 4, 5], outcome=['stop', 'target', 'ambiguous', 'target', 'timeout'],
            r_low=[-1.2, 1.5, -1., 1.5, .25], r_high=[-1.2, 1.5, 1.5, 1.5, .25],
            risk_pips=[2., 4., 5., 4., 1.], agreement=[True, True, False, False, True],
            rf2=[True, True, True, False, True]))
        result = c.scorecard(rows)['rules']
        self.assertAlmostEqual(result['agreement']['recall_low'], 1/3)
        self.assertAlmostEqual(result['agreement']['recall_high'], 1/2)
        self.assertAlmostEqual(result['agreement']['low']['extra_005R']['max_dd_R'], 1.25)
        self.assertAlmostEqual(result['agreement']['low']['extra_half_pip']['net_R'], -.325)
        self.assertAlmostEqual(result['rf2']['high']['extra_005R']['net_R'], 1.85)
        for invalid in [rows.assign(risk_pips=0), rows.assign(outcome='missing'),
                        rows.assign(r_low=np.nan), rows.assign(agreement=1)]:
            with self.assertRaisesRegex(ValueError, 'scorecard'):
                c.scorecard(invalid)

    def test_quote_identity_is_anchored_to_original_decisions(self):
        old = c.recovery.archive(2026)
        quotes = pd.DataFrame(dict(
            time=old.entry, side=np.where(old.direction == 'long', 'BUY', 'SELL'),
            rf2=old.RF2, agreement=old.agreement, expanded=old.top_decile_exception,
            move=old.move_scaled_tp_R, payoff=old.expected_payoff_tp_R,
            original=np.where(old.agreement, 'target', 'stop'),
            fixedR=np.where(old.agreement, 1.5, -1.), scaledR=0., risk_pips=2.))
        picks = pd.DataFrame(dict(entry=old.entry, sign=np.where(old.direction == 'long', 1, -1),
                                  rf2=~old.RF2, agreement=~old.RF2))
        report, _ = c.quote_comparison(picks, quotes)
        self.assertEqual(report['rules']['agreement']['targets'], 0)
        self.assertEqual(report['rules']['archived_agreement']['targets'], 11)
        self.assertEqual(report['agreement_changes']['removed']['entries'], 11)
        self.assertFalse(report['descriptive_pass'])
        for invalid in [quotes.iloc[1:], quotes.assign(move=-1), quotes.assign(risk_pips=0),
                        quotes.assign(agreement=False), quotes.assign(time=quotes.time+900)]:
            with self.assertRaises(ValueError):
                c.quote_comparison(picks, invalid)


@unittest.skipUnless(len(list((s.ROOT.parent/'private').glob('earlier-history-*/raw'))) == 1,
                     'Requires the private 2021–22 batch')
class ExpandedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.x, cls.labels, cls.calendar = history.load(history.saved_batch())
        cls.scores, cls.test_rows, cls.folds = c.predict(cls.d, cls.x, cls.labels)

    def test_overlap_and_annual_population(self):
        self.assertEqual(len(self.d), 902)
        self.assertEqual(len(self.calendar['earlier']['resolved_dates']), 3)
        self.assertFalse(self.calendar['earlier']['unresolved_dates'])
        self.assertEqual(len(self.calendar['archive_grid_dates']), 16)
        t = pd.to_datetime(self.d.entry, unit='s')
        self.assertEqual(int(t.between('2022-11-01', '2023-01-01', inclusive='left').sum()), 24)
        self.assertEqual(self.d.groupby('year').size().to_dict(), history.COUNTS)
        self.assertEqual(len(self.test_rows), 610)
        self.assertTrue(self.test_rows.entry.is_unique)
        self.assertEqual(len(self.scores), 1226)
        self.assertTrue((~self.test_rows.agreement | self.test_rows.rf2).all())
        self.assertFalse(self.scores.fused_gate_changed.any())
        for row, expected in zip(self.folds, [(127,159,147), (283,147,157),
                                              (427,157,153), (580,153,153)]):
            self.assertEqual((row['training'], row['calibration'], row['test']), expected)
            subset = self.scores[self.scores.fold == row['year']]
            cal = subset[subset.role == 'calibration']
            for key in ('rf', 'lr'):
                previous = sorted(cal[key+'_score'], reverse=True)
                self.assertTrue(subset[key+'_cut'].eq(previous[(len(previous)-1)//3]).all())

    def test_later_outcomes_and_features_do_not_change_earlier_decisions(self):
        labels, x = self.labels.copy(), self.x.copy()
        labels.loc[self.d.year >= 2022, 'outcome'] = 'unavailable'
        x.loc[self.d.year >= 2024, :] = np.nan
        got, meta = c.fold(self.d, x, labels, 2023)
        expected = self.scores.loc[self.scores.fold == 2023]
        pd.testing.assert_frame_equal(got.reset_index(drop=True), expected, check_exact=True)
        self.assertEqual(meta, self.folds[0])
        with self.assertRaisesRegex(ValueError, 'Misaligned'):
            c.fold(self.d, x.iloc[::-1], labels, 2023)

    def test_independent_2026_fit_uses_only_the_four_earlier_years(self):
        fit = (self.d.year <= 2024) & self.labels.outcome.ne('ambiguous')
        y = self.labels.outcome.loc[fit].eq('target')
        x = self.x.to_numpy()
        forest = s.RandomForestClassifier(n_estimators=300, random_state=42, max_depth=2,
                                          min_samples_leaf=8, max_features=1, n_jobs=1)
        z = self.x[['breakout', 'h1_distance']].to_numpy()
        rf = forest.fit(z[fit], y).predict_proba(z[self.d.year == 2026])[:, 1]
        mean, std = x[fit].mean(axis=0), x[fit].std(axis=0)
        scaled = (x-mean)/std
        lr = s.LogisticRegression(C=.1, max_iter=1000).fit(scaled[fit], y)
        actual = self.test_rows.loc[self.test_rows.year == 2026]
        np.testing.assert_array_equal(actual.rf_score, rf)
        np.testing.assert_allclose(actual.lr_score, lr.predict_proba(scaled[self.d.year == 2026])[:, 1],
                                   atol=1e-12, rtol=0)
        self.assertEqual((int(actual.rf2.sum()), int(actual.agreement.sum())), (49, 12))

    def test_inputs_recomputed_without_entry_or_future_bars(self):
        _, m, _, _ = history.join_history(history.saved_batch())
        for pos in (0, 268, 291, 292, 901):
            row = self.d.iloc[[pos]].reset_index(drop=True)
            prefix = m.iloc[:row.i.iloc[0]]
            actual = s.predictors(row, prefix, s.precompute(prefix))
            np.testing.assert_allclose(actual, self.x.iloc[[pos]], atol=1e-13, rtol=0)


if __name__ == '__main__':
    unittest.main()
