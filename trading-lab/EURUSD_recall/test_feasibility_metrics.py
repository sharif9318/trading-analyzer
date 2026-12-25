"""Synthetic paired paths and independent checks of timing, costs and missing cases."""
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from development_quotes import Quote
from feasibility_metrics import gate_audit, summarize
from gate_audit import pd


@dataclass(frozen=True)
class Pair:
    first: Quote
    later: Quote
    feasible: bool


class FeasibilityTests(unittest.TestCase):
    def setUp(self):
        # Exercise the real validator using a synthetic decision digest.
        days = pd.date_range('2024-01-01', periods=157).append(
            pd.date_range('2025-01-01', periods=153))
        rows = pd.DataFrame(dict(entry=days.as_unit('s').astype('int64'), sign=-1,
                                 quarter=days.to_period('Q').astype(str),
                                 outcome='target', risk_pips=100., r_low=1.5, r_high=1.5,
                                 expanding=False, rolling_12=False,
                                 expanding_rf2=True, rolling_12_rf2=True))
        rows.loc[[0, 1, 2, 157], 'expanding'] = True
        rows.loc[[2, 3, 4], 'rolling_12'] = True
        keys = ['entry', 'sign', *gate_audit.FLAGS]
        digest = sha256(rows[keys].to_numpy(dtype='<i8').tobytes()).hexdigest()
        self.enterContext(patch.object(gate_audit, 'DECISIONS', digest))
        self.rows = rows

        def pair(i, first, later):
            def quote(values, ms):
                spread, risk, gross = values
                outcome = 'target' if gross == 1.5 else 'stop' if gross <= -1 else 'timeout'
                return Quote(int(rows.entry.iloc[i]), -1, ms, spread, risk, outcome, gross)
            return Pair(quote(first, 5), quote(later, 20), first[0] < first[1]*10)

        self.pairs = [
            pair(0, (20, 2., -1.), (10, 5., 1.5)),    # equality veto loses a later hit
            pair(1, (10, 4., 1.5), (30, 2., -1.5)),  # later immediate stop still counts
            pair(2, (10, 2., -.2), (10, 2., 1.5)),
            pair(3, (10, 2., -.2), (10, 5., .2)),
            pair(157, (30, 2., -1.5), (10, 2., -1.3))]

    def test_paired_denominators_overshoot_and_timing(self):
        result = summarize(self.rows, self.pairs)
        json.dumps(result, allow_nan=False)
        pooled = result['pooled']
        self.assertEqual((pooled['checked'], pooled['unknown'], pooled['complete']), (5, 305, False))
        self.assertEqual([pooled[k+'_pool_targets'] for k in ('first', 'later')], [1, 2])
        arm = pooled['expanding']
        self.assertEqual((arm['eligible'], arm['checked'], arm['unknown']), (4, 4, 0))
        self.assertEqual(arm['first']['recall'], 1.)
        self.assertEqual(arm['first']['immediate_stops'], 2)
        self.assertEqual((arm['skipped']['hits'], arm['skipped']['stops']), (1, 1))
        self.assertAlmostEqual(arm['skipped']['avoided_loss_R'], 1.35)
        self.assertAlmostEqual(arm['skipped']['avoided_half_pip_loss_R'], 1.55)
        self.assertEqual((arm['gated']['precision'], arm['gated']['recall']), (.5, .5))
        self.assertEqual(arm['gated']['immediate_stops'], 1)
        self.assertEqual(arm['gated_minus_later']['recall_pp'], -50.)
        self.assertAlmostEqual(arm['gated_minus_later']['net_R'], -.1)
        self.assertAlmostEqual(arm['gated']['gross_R'], 0.)
        self.assertAlmostEqual(arm['gated']['net_R'], -.1)
        self.assertAlmostEqual(arm['gated']['half_pip_R'], -.5)
        self.assertAlmostEqual(arm['gated']['max_dd_R'], 1.55)
        self.assertAlmostEqual(arm['gated']['half_pip_max_dd_R'], 1.75)
        self.assertEqual(arm['timing']['median_gap_ms'], 15.)
        self.assertEqual(arm['timing']['targets_lost'], 1)
        self.assertEqual(arm['timing']['targets_gained'], 2)
        self.assertEqual(arm['timing']['risk_changed'], 2)
        self.assertEqual(arm['timing']['spread_wider'], 1)
        self.assertEqual(arm['timing']['spread_narrower'], 2)
        self.assertEqual(pooled['rolling_12']['later']['recall'], .5)
        self.assertEqual(pooled['rolling_12']['later']['timeouts'], 1)
        self.assertEqual(pooled['rolling_12']['gated_minus_later']['net_R'], 0.)

    def test_unknowns_inside_and_outside_the_selection(self):
        annual = summarize(self.rows, self.pairs)['annual']
        rolling = annual['2024']['rolling_12']
        self.assertEqual(rolling['unknown'], 1)
        self.assertEqual(rolling['later']['precision_bounds'], [1/3, 2/3])
        self.assertEqual(rolling['later']['recall_bounds'], [1/154, 2/3])
        self.assertEqual(rolling['gated']['recall_bounds'], [1/155, 2/3])
        self.assertAlmostEqual(rolling['gated']['upper_net_R'], 1.45+.15+1.45)
        self.assertAlmostEqual(rolling['gated']['upper_half_pip_R'], 1.25+.1+1.5)
        self.assertIsNone(annual['2025']['all']['gated']['precision'])
        self.assertIsNone(annual['2025']['all']['later']['recall'])
        self.assertIsNone(annual['2025']['all']['gated_minus_later']['recall_pp'])
        self.assertAlmostEqual(annual['2025']['all']['gated_minus_later']['net_R'], 1.35)
        # All candle outcomes can change without affecting a single quote metric.
        changed = self.rows.assign(outcome='stop', r_low=-1., r_high=-1., risk_pips=.1)
        self.assertEqual(annual, summarize(changed, self.pairs)['annual'])

    def test_complete_and_empty_coverage(self):
        base = self.pairs[1]
        complete = [Pair(replace(base.first, entry=i), replace(base.later, entry=i), True)
                    for i in self.rows.entry]
        full = summarize(self.rows, complete)['pooled']
        self.assertTrue(full['complete'])
        self.assertEqual(full['all']['first']['recall_bounds'], [1., 1.])
        self.assertEqual(full['all']['later'], full['all']['gated'])
        self.assertEqual(full['all']['later']['upper_net_R'], full['all']['later']['net_R'])
        empty = summarize(self.rows, [])
        json.dumps(empty, allow_nan=False)
        self.assertFalse(empty['pooled']['complete'])
        self.assertIsNone(empty['pooled']['all']['first']['precision'])
        self.assertEqual(empty['pooled']['all']['later']['precision_bounds'], [0., 1.])

    def test_execution_criteria_require_both_complete_years(self):
        immediate = Pair(self.pairs[0].first, self.pairs[1].later, False)

        def make(i, p):
            entry = int(self.rows.entry.iloc[i])
            return Pair(replace(p.first, entry=entry), replace(p.later, entry=entry), p.feasible)

        # A single avoided next-quote stop and no lost hits in each year.
        complete = [make(i, immediate if i in (0, 157) else self.pairs[2])
                    for i in range(len(self.rows))]
        full = summarize(self.rows, complete)
        self.assertTrue(full['execution_research_pass'])
        self.assertTrue(all(full['criteria']['2024'].values()))
        partial = summarize(self.rows, complete[:-1])
        self.assertFalse(partial['execution_research_pass'])
        self.assertIsNone(partial['criteria']['2025'])
        # Avoiding an ordinary stop improves returns but misses the immediate-stop test.
        complete[157] = self.pairs[-1]
        ordinary = summarize(self.rows, complete)
        self.assertFalse(ordinary['execution_research_pass'])
        self.assertFalse(ordinary['criteria']['2025']['fewer_immediate_stops'])
        # Profitable savings on balance cannot make up for a vetoed later hit.
        complete[158] = make(158, immediate)
        complete[159] = make(159, self.pairs[0])
        lost = summarize(self.rows, complete)
        self.assertFalse(lost['execution_research_pass'])
        self.assertTrue(lost['criteria']['2025']['improved_net'])
        self.assertFalse(lost['criteria']['2025']['no_lost_targets'])

    def test_invalid_pair_and_changed_decisions(self):
        p = self.pairs[0]
        for bad in (dict(entry=p.first.entry+1), dict(side=1), dict(delay_ms=5),
                    dict(delay_ms=30000), dict(risk_pips=0.), dict(gross=float('nan')),
                    dict(spread_points=50), dict(outcome='timeout')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                summarize(self.rows, [replace(p, later=replace(p.later, **bad))])
        for bad in ([replace(p, feasible=True)], [p, p], self.pairs[::-1]):
            with self.assertRaises(ValueError):
                summarize(self.rows, bad)
        with self.assertRaisesRegex(ValueError, 'frozen'):
            summarize(self.rows.assign(expanding=True), self.pairs)


if __name__ == '__main__':
    unittest.main()
