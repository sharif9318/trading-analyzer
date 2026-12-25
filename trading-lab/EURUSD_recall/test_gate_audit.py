"""Nested selection, shared ambiguity and strict annual alignment."""
from itertools import product
import json
import unittest

import gate_audit as gate
from gate_audit import np, pd


class GateTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame(dict(
            outcome=['target', 'ambiguous', 'ambiguous', 'stop', 'timeout', 'ambiguous'],
            r_low=[1.5, -1., -1., -1.2, .4, -1.], r_high=[1.5, 1.5, 1.5, -1.2, .4, 1.5],
            risk_pips=[2., 4., 5., 1., 2., 3.],
            arm_rf2=[True, True, True, True, True, False],
            arm=[True, True, False, False, False, False]))

    def test_bounds_equal_enumeration_including_uncertain_skip(self):
        result = gate.comparison(self.rows, 'arm')
        effect = result['agreement_minus_rf2']
        self.assertEqual(result['rules']['vetoed']['timeouts'], 1)
        outcomes, same_count = [], []
        for choices in product([False, True], repeat=3):
            d = self.rows.copy()
            unknown = d.outcome.eq('ambiguous')
            d.loc[unknown, 'outcome'] = np.where(choices, 'target', 'stop')
            d['r'] = np.where(d.outcome.eq('target'), d.r_high, d.r_low)

            def metrics(mask):
                selected = d.loc[mask]
                hits = selected.outcome.eq('target').sum()
                return np.array([100*hits/len(selected), 100*hits/d.outcome.eq('target').sum(),
                                 selected.r.sum(), (selected.r-.05).sum(),
                                 (selected.r-.5/selected.risk_pips).sum()])
            kept, base = metrics(d.arm), metrics(d.arm_rf2)
            outcomes.append(kept-base)
            same_count.append(kept[2:] - base[2:]*d.arm.sum()/d.arm_rf2.sum())
        actual = [effect['precision_pp'], effect['recall_pp'],
                  *(effect['net_R'][cost] for cost in gate.COSTS)]
        expected = [np.min(outcomes, axis=0), np.max(outcomes, axis=0)]
        np.testing.assert_allclose(actual, np.array(expected).T, atol=1e-12)
        adjusted = [result['net_R_above_same_count_rf2'][key] for key in gate.COSTS]
        limits = [np.min(same_count, axis=0), np.max(same_count, axis=0)]
        np.testing.assert_allclose(adjusted, np.array(limits).T, atol=1e-12)

    def test_nested_selection_and_zero_effect(self):
        with self.assertRaisesRegex(ValueError, 'contained'):
            gate.comparison(self.rows.assign(arm=True), 'arm')
        same = self.rows.assign(arm=self.rows.arm_rf2)
        effect = gate.comparison(same, 'arm')['agreement_minus_rf2']
        for pair in [effect['precision_pp'], effect['recall_pp'], *effect['net_R'].values()]:
            self.assertEqual(pair, [0., 0.])

    def test_no_targets_has_undefined_recall(self):
        rows = self.rows.assign(outcome='stop', r_low=-1., r_high=-1.)
        result = gate.comparison(rows, 'arm')
        self.assertIsNone(result['agreement_minus_rf2']['recall_pp'])
        self.assertIsNone(result['rules']['agreement']['recall_low'])


@unittest.skipUnless(len(list((gate.c.s.ROOT.parent/'private').glob('earlier-history-*/raw'))) == 1,
                     'Requires the private 2021–22 batch')
class AnnualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = gate.candle_rows()

    def test_frozen_annual_comparisons(self):
        result = gate.audit(self.rows)
        json.dumps(result, allow_nan=False)
        self.assertEqual([x['candidates'] for x in result['annual'].values()], [157, 153])
        self.assertEqual(len(result['quarterly_effects']), 8)
        self.assertEqual(result['pooled']['candidates'], 310)
        for name, expected in zip(gate.ARMS, [(107, 61, 46, 9), (110, 49, 61, 15)]):
            rules = result['pooled'][name]['rules']
            self.assertEqual((rules['rf2']['selected'], rules['agreement']['selected'],
                              rules['vetoed']['selected'], rules['vetoed']['targets']), expected)

    def test_replacement_outcomes_preserve_decisions(self):
        resolved = self.rows.copy()
        resolved.loc[resolved.outcome == 'ambiguous', 'outcome'] = 'stop'
        resolved['r_high'] = resolved.r_low
        resolved['risk_pips'] *= 1.2
        result = gate.audit(resolved)
        self.assertEqual(result['pooled']['ambiguous'], 0)
        for name in gate.ARMS:
            effect = result['pooled'][name]['agreement_minus_rf2']
            self.assertEqual(*effect['precision_pp'])

    def test_invalid_or_incomplete_inputs(self):
        d = self.rows
        for bad in (d.iloc[1:], d.iloc[::-1], d.assign(entry=d.entry+900),
                    d.assign(sign=-d.sign), d.assign(quarter='2025Q1'),
                    d.assign(rolling_12=~d.rolling_12), d.assign(outcome='missing'),
                    d.assign(risk_pips=0), d.assign(risk_pips=np.inf), d.assign(r_low=np.nan)):
            with self.assertRaises(ValueError):
                gate.audit(bad)


if __name__ == '__main__':
    unittest.main()
