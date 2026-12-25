"""Synthetic broker grids and the frozen calendar summary."""
import unittest

from session_audit import HOUR, QUARTER, archived, audit, pd


DAY = pd.Timedelta(days=1)
MONDAY = pd.Timestamp('2022-06-13')


def grids(day, first_hour=1, stop_hour=17):
    return tuple(pd.DataFrame({'time': pd.date_range(
        day+first_hour*HOUR, day+stop_hour*HOUR, freq=step, inclusive='left'
    )}) for step in (QUARTER, HOUR))


class SessionTests(unittest.TestCase):
    def test_calendar_counts_missing_boundary_days_and_excludes_stop(self):
        m, h = grids(MONDAY)
        report = audit(m, h, MONDAY, MONDAY+3*DAY)
        self.assertEqual(report['complete_weekdays'], 1)
        self.assertEqual(report['missing_weekdays'], 2)
        self.assertEqual(report['unexpected_weekdays'], 2)
        prior = audit(m, h, MONDAY-3*DAY, MONDAY)
        self.assertEqual(prior['missing_weekdays'], 1)
        self.assertEqual(prior['weekend_days'], 2)
        self.assertEqual(prior['observed_weekend_days'], 0)

    def test_partial_windows_and_disagreements_can_overlap(self):
        m, h = grids(MONDAY)
        # One absent M15 slot and a different absent H1 in the same day.
        result = audit(m.drop(0), h.drop(15), MONDAY, MONDAY+DAY)
        for key in ('partial_reference', 'partial_scan', 'mismatched_grids',
                    'unexpected_weekdays', 'unresolved_weekdays'):
            self.assertEqual(result[key], 1, key)
        shared = audit(m.drop([0, 1, 2, 3]), h.drop(0), MONDAY, MONDAY+DAY)
        self.assertEqual(shared['partial_reference'], 1)
        self.assertEqual(shared['mismatched_grids'], 0)
        self.assertEqual(shared['unexpected_weekdays'], 1)
        single = audit(m, h.iloc[:0], MONDAY, MONDAY+DAY)
        self.assertEqual(single['missing_weekdays'], 0)
        self.assertEqual(single['mismatched_grids'], 1)
        ref_only = audit(*grids(MONDAY, 1, 8), MONDAY, MONDAY+DAY)
        self.assertEqual(ref_only['observed_without_scan'], 1)

    def test_holiday_like_dates_still_need_verification(self):
        late = pd.Timestamp('2024-01-02')
        for hour in (8, 9):
            m, h = grids(late, hour)
            report = audit(m, h, late-DAY, late+DAY)
            self.assertEqual(report['missing_weekdays'], 1)
            self.assertEqual(report['no_reference_with_scan'], 1)
            self.assertEqual(report['partial_scan'], int(hour == 9))
            self.assertEqual(report['holiday_like_weekdays'], 2)
            self.assertEqual(report['unresolved_weekdays'], 2)
            self.assertEqual(report['unexpected_weekdays'], 0)
            broken = audit(m.drop(1), h, late, late+DAY)
            self.assertEqual(broken['unexpected_weekdays'], 1)
            self.assertEqual(broken['holiday_like_weekdays'], 0)
        ordinary = audit(*grids(MONDAY, 8), MONDAY, MONDAY+DAY)
        self.assertEqual(ordinary['unexpected_weekdays'], 1)

    def test_weekend_activity_is_separate(self):
        sunday = MONDAY-DAY
        for first in (8, 23):
            report = audit(*grids(sunday, first, 24), sunday, MONDAY)
            self.assertEqual(report['observed_weekend_days'], 1)
            self.assertEqual(report['weekend_days_in_window'], int(first == 8))
            self.assertEqual(report['unresolved_weekdays'], 0)
            self.assertEqual(report['no_reference_with_scan'], 0)

    def test_bad_time_labels_are_rejected(self):
        m, h = grids(MONDAY)
        for invalid in (m.iloc[::-1], pd.concat([m, m.tail(1)]),
                        m.assign(time=m.time.dt.tz_localize('UTC')),
                        m.assign(time=m.time+pd.Timedelta(seconds=1)),
                        m.assign(time=pd.NaT), m.assign(time=0)):
            with self.assertRaises(ValueError):
                audit(invalid, h, MONDAY, MONDAY+DAY)
        for start in (MONDAY+DAY, MONDAY+HOUR, MONDAY.tz_localize('UTC'), pd.NaT):
            with self.assertRaisesRegex(ValueError, 'midnight'):
                audit(m, h, start, MONDAY+DAY)

    def test_archived_time_columns(self):
        self.assertEqual(archived(), dict(
            weekdays=1021, complete_weekdays=1010, unresolved_weekdays=11,
            holiday_like_weekdays=11, unexpected_weekdays=0, missing_weekdays=6,
            no_reference_with_scan=5, observed_without_scan=0, partial_reference=0,
            partial_scan=1, mismatched_grids=0, weekend_days=409,
            observed_weekend_days=15, weekend_days_in_window=0))


if __name__ == '__main__':
    unittest.main()
