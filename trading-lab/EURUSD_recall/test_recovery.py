"""Offline recovery tests. No installed terminal or live quotes required."""
import unittest
from unittest.mock import patch

import recovery as r
from recovery import np, pd


class SelectionTests(unittest.TestCase):
    def test_union_is_disjoint_and_inclusive_at_cut(self):
        rf = np.array([True, True, False, False, False])
        agreement = np.array([True, False, False, False, False])
        scores = np.array([0., .99, .2, .2, .19])
        add, take = r.select(rf, agreement, scores, .2)
        np.testing.assert_array_equal(add, [False, False, True, True, False])
        np.testing.assert_array_equal(take, [True, False, True, True, False])
        with self.assertRaises(ValueError):
            r.select(rf, ~rf, scores, .2)
        scores[0] = np.nan
        with self.assertRaises(ValueError):
            r.select(rf, agreement, scores, .2)

    def test_returns_start_at_zero_and_charge_only_selected_entries(self):
        frame = pd.DataFrame({
            'month': ['a']*5,
            'rf2': [True, True, False, False, False],
            'agreement': [True, False, False, False, False],
            'expanded': [True, True, False, False, False],
            'recovery': [False, False, True, True, False],
            'combined': [True, False, True, True, False],
            'original': ['stop', 'stop', 'target', 'timeout', 'target'],
            'fixedR': [-1.2, -1., 1.5, .25, 1.5],
            'scaledR': [-1.2, -1., -1.1, .25, 2.0],
        })
        cards = r.quote_scorecard(frame)
        c = cards['combined']
        self.assertEqual(c['hits'], 1)
        self.assertEqual(c['precision'], 1/3)
        self.assertEqual(c['recall_all'], .5)
        self.assertEqual(c['recall_skipped'], .5)
        self.assertAlmostEqual(c['fixed']['net_R'], .40)
        self.assertAlmostEqual(c['scaled']['max_dd_R'], 2.40)
        self.assertAlmostEqual(c['scaled']['net_R'], -2.20)
        self.assertAlmostEqual(c['scaled']['stress_010_R'], -2.35)
        self.assertFalse(r.compare(cards)['preliminary_pass'])
        intervals = r.paired_months(frame)
        for bound in intervals['scaled_delta_R']['percentiles']:
            self.assertAlmostEqual(bound, cards['recovery']['scaled']['net_R'])
        self.assertEqual(intervals['recall_pp']['percentiles'], [50., 50.])

    def test_purge_outcome_windows_at_both_boundaries(self):
        dates = ['2024-12-30', '2024-12-31 19:00', '2025-01-02',
                 '2025-12-31 19:15', '2026-01-02']
        stamps = pd.to_datetime(dates, format='mixed', utc=True)
        data = pd.DataFrame({'entry': stamps.as_unit('s').asi8, 'year': stamps.year})
        tr, cal, ev = r.split(data, 2026)
        self.assertEqual([x.tolist() for x in [tr, cal, ev]], [[0], [2], [4]])


class FrozenStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.m, cls.h = r.s.inputs()
        cls.X = r.s.context(cls.d, cls.m, cls.h)
        cls.model, cls.meta = r.fit_and_lock(cls.d, cls.X, 2026)
        cls.saved = r.archive(2026)
        cls.picks = r.decisions(cls.d, cls.X, 2026, cls.model, r.LOCKS[2026][0], cls.saved)

    def test_later_labels_and_evaluation_features_cannot_affect_fit_or_cutoff(self):
        fake = self.d.copy()
        fake.loc[fake.year >= 2025, ['outcome', 'exit_bar']] = ['target', 1]
        X = self.X.copy()
        X.loc[fake.year == 2026, :] = 0.
        model, meta = r.fit_and_lock(fake, X, 2026)
        self.assertEqual(meta, self.meta)
        self.assertEqual(meta['calibration_group_sha256'], r.LOCKS[2026][1])
        self.assertAlmostEqual(meta['cutoff'], r.LOCKS[2026][0], places=12)
        self.assertEqual((meta['fitted'], meta['rf2_rejected']), (297, 102))
        np.testing.assert_array_equal(model[-1].coef_, self.model[-1].coef_)
        np.testing.assert_array_equal(model[0].mean_, self.model[0].mean_)
        with patch.dict(r.LOCKS, {2026: (meta['cutoff'], 'wrong calibration group')}):
            with self.assertRaisesRegex(ValueError, 'Calibration changed'):
                r.locked_decisions(fake, X, 2026)

    def test_only_closed_bars_and_archived_decision_fields_affect_selection(self):
        i = self.d.index[self.d.year.eq(2026)][0]
        entry = self.d.loc[i]
        prior = r.s.context(self.d.loc[[i]].reset_index(drop=True),
                            self.m.iloc[:int(entry.i)], self.h.iloc[:int(entry.j)+1])
        np.testing.assert_array_equal(prior[r.FEATURES].iloc[0], self.X[r.FEATURES].loc[i])
        clean = self.saved[['entry', 'direction', 'broker_time', 'month', 'last_input_m15',
                            'last_input_h1', 'RF2', 'agreement', 'top_decile_exception',
                            'move_scaled_tp_R', 'expected_payoff_tp_R']]
        picks = r.decisions(self.d, self.X, 2026, self.model, r.LOCKS[2026][0], clean)
        pd.testing.assert_frame_equal(picks, self.picks)
        self.assertEqual(len(picks), 153)
        self.assertTrue(picks.recovery_score.between(0, 1).all())
        self.assertFalse((picks.rf2 & picks.recovery).any())
        self.assertTrue((picks.combined == (picks.agreement | picks.recovery)).all())
        self.assertEqual((picks.agreement.sum(), picks.recovery.sum()), (11, 11))

    def test_complete_matching_ledger_required(self):
        q = self.picks.assign(original='stop', fixedR=-1., scaledR=-1.)
        self.assertEqual(len(r.align_quotes(self.picks, q)), 153)
        for bad in [q.iloc[1:], q.iloc[::-1], q.assign(time=0), q.assign(side='BUY'),
                    q.assign(rf2=False), q.assign(agreement=False), q.assign(expanded=False),
                    q.assign(move=0.), q.assign(payoff=0.), q.assign(original='ambiguous'),
                    q.assign(scaledR=np.nan)]:
            with self.assertRaises(ValueError):
                r.align_quotes(self.picks, bad)

    def test_earlier_split_has_separate_vintage_and_retains_ambiguity(self):
        picks, meta, saved = r.locked_decisions(self.d, self.X, 2025)
        self.assertEqual((meta['fit_years'], meta['calibration_year']), ([2023], 2024))
        cards = r.earlier_scorecard(picks, saved)
        self.assertEqual(cards['agreement']['ambiguous'], 1)
        self.assertEqual(cards['combined']['selected'],
                         cards['agreement']['selected'] + cards['recovery']['selected'])
        self.assertLess(cards['combined']['scaled_low']['net_R'],
                        cards['combined']['scaled_high']['net_R'])


if __name__ == '__main__':
    unittest.main()
