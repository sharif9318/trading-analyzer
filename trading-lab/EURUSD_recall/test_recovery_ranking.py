"""Synthetic ranking diagnostics, independent of model fitting and broker exports."""
from functools import lru_cache
from itertools import product
import json
import unittest

from recovery_ranking import np, pd, ranking, candle_ranking


def frame(labels, values, months=None, rf2=None):
    return pd.DataFrame(dict(original=labels, recovery_score=values,
                             month=months or ['a'] * len(labels),
                             rf2=rf2 or [False] * len(labels)))


def pair_auc(labels, scores):
    pairs = [(a > b) + .5 * (a == b) for i, a in enumerate(scores) if labels[i]
             for j, b in enumerate(scores) if not labels[j]]
    return sum(pairs) / len(pairs) if pairs else None


class RankingTests(unittest.TestCase):
    def test_tied_groups_timeout_and_excluded_forest(self):
        data = frame(['target', 'timeout', 'stop', 'target', 'stop'],
                     [.8, .8, .5, .1, 1.], rf2=[False]*4 + [True])
        got = ranking(data)
        self.assertEqual(got['n'], 4)
        self.assertEqual(got['hits'], 2)
        self.assertEqual(got['prevalence'], .5)
        self.assertEqual(got['auc'], .375)
        self.assertEqual(got['average_precision'], .5)
        self.assertEqual(got, ranking(data.iloc[::-1]))
        self.assertEqual(got['intervals']['auc']['percentiles'], [.375, .375])

    def test_bootstrap_against_direct_resampling_of_rows_including_empty_month(self):
        data = frame(['target', 'stop', 'timeout', 'target', 'stop'],
                     [.7, .7, .9, .5, .1], ['b', 'b', 'a', 'c', 'd'], [False]*4+[True])
        blocks = [[(.9, False)], [(.7, True), (.7, False)], [(.5, True)], []]

        @lru_cache(None)
        def direct(indices):
            sample = [row for i in indices for row in blocks[i]]
            scores = [s for s, _ in sample]
            labels = [y for _, y in sample]
            if not any(labels):
                return None, None, None
            precision = []
            for s, hit in sample:
                if hit:
                    group = [y for score, y in sample if score >= s]
                    precision.append(sum(group) / len(group))
            ap = sum(precision) / len(precision)
            return pair_auc(labels, scores), ap, ap - sum(labels) / len(labels)

        draws = np.random.default_rng(20261225).integers(4, size=(10000, 4))
        samples = [direct(tuple(sorted(row))) for row in draws]
        actual = ranking(data)['intervals']
        for name, values in zip(['auc', 'average_precision', 'ap_minus_prevalence'], zip(*samples)):
            valid = [x for x in values if x is not None]
            self.assertEqual(actual[name]['undefined'], len(samples) - len(valid))
            np.testing.assert_allclose(actual[name]['percentiles'], np.percentile(valid, [2.5, 97.5]))

    def test_candle_extremes_against_brute_force_including_ties(self):
        scores = [.1, .3, .5, .5, .9, .3]
        for known in product(['target', 'stop'], repeat=2):
            data = frame([*known] + ['ambiguous']*4, scores)
            got = candle_ranking(data)
            self.assertEqual((got['n'], got['ambiguous'], got['clear_n']), (6, 4, 2))
            labels = [x == 'target' for x in known]
            self.assertEqual(got['clear_auc'], pair_auc(labels, scores[:2]))
            possible = [pair_auc(labels + list(bits), scores)
                        for bits in product([False, True], repeat=4)]
            valid = [x for x in possible if x is not None]
            np.testing.assert_allclose(got['auc_bounds'], [min(valid), max(valid)])

    def test_undefined_values_are_counted_and_json_safe(self):
        for label, ap in [('target', 1.), ('stop', None)]:
            data = frame([label], [.4])
            got = ranking(data)
            self.assertIsNone(got['auc'])
            self.assertEqual(got['average_precision'], ap)
            self.assertEqual(got['intervals']['auc'], dict(percentiles=[None, None], undefined=10000))
            self.assertEqual(candle_ranking(data)['auc_bounds'], [None, None])
            json.dumps(got, allow_nan=False)

    def test_malformed_inputs_fail(self):
        data = frame(['target', 'stop'], [.1, .8])
        for bad in [data.assign(rf2=1), data.assign(rf2=True), data.assign(month=None),
                    data.assign(original='unknown'), data.assign(recovery_score='1'),
                    data.assign(recovery_score=np.nan), data.assign(recovery_score=1.1)]:
            for fn in (ranking, candle_ranking):
                with self.assertRaises(ValueError):
                    fn(bad)
        with self.assertRaises(ValueError):
            ranking(data.assign(original='ambiguous'))


if __name__ == '__main__':
    unittest.main()
