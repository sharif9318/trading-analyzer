import unittest

import rf2_parity as audit
from rf2_parity import np


class ParityTests(unittest.TestCase):
    def test_single_rounding_can_break_a_symmetric_tie(self):
        left = audit.proxies(9, 4, 9, 1)
        right = audit.proxies(9, 1, 9, 4)
        self.assertEqual(left[0], right[0])
        self.assertEqual(np.nextafter(left[1], np.inf), right[1])

    def test_distinct_leaf_size_and_first_maximum(self):
        # Positions 8 and 9 tie exactly. Replicating each sample in the
        # bootstrap cannot make any other position eligible.
        x = np.arange(17, dtype=np.float32)
        w = np.full(17, 2)
        hits = np.zeros(17, dtype=int)
        hits[8] = 2
        self.assertEqual(audit.best_split(x, w, hits, False), 7.5)
        with self.assertRaisesRegex(ValueError, 'eligible'):
            audit.best_split(x[:15], w[:15], hits[:15], False)

    def test_guard_against_unsupported_features(self):
        with self.assertRaisesRegex(ValueError, 'distinct'):
            audit.refit([[0., 0.], [0., 1.]], [0, 1], [[0., 1.]])

    def test_both_annual_archives_and_held_out_label_invariance(self):
        d, _, _ = audit.s.inputs()
        for year in (2025, 2026):
            masked = d.copy()
            masked.loc[masked.year >= year-1, 'outcome'] = 'ambiguous'
            report = audit.audit(masked, year)
            self.assertEqual(report['evaluation'], 153)
            self.assertEqual(report['changed_trees'], [] if year == 2025 else [
                {'tree': 169, 'root': True}])
            self.assertEqual(report['scores']['separate']['max_abs_error'], 0)
            self.assertEqual(report['scores']['fused']['outside_1e_11'], 0 if year == 2025 else 153)
            for row in report['scores'].values():
                self.assertEqual(row['decisions_changed'], 0)
                self.assertEqual(row['calibration_changed'], 0)
                self.assertEqual(row['top_decile_calibration_changed'], 0)


if __name__ == '__main__':
    unittest.main()
