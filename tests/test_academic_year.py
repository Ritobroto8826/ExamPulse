"""Academic-year maths: the session runs 1 April -> 31 March (owner decision)."""
import unittest
from datetime import date

import pandas as pd

from database import academic_year, academic_years_in, filter_by_year, year_bounds


class AcademicYearTests(unittest.TestCase):
    def test_session_boundary_is_one_april(self):
        cases = {
            date(2026, 3, 31): "2025-26",   # last day of the old session
            date(2026, 4, 1): "2026-27",    # first day of the new session
            date(2026, 11, 29): "2026-27",  # mid-session
            date(2027, 1, 1): "2026-27",    # January stays put
            date(2027, 3, 31): "2026-27",
            date(2027, 4, 1): "2027-28",
        }
        for day, label in cases.items():
            self.assertEqual(academic_year(day), label, day)

    def test_year_bounds_are_half_open_april_to_april(self):
        start, end = year_bounds("2026-27")
        self.assertEqual((start, end), (date(2026, 4, 1), date(2027, 4, 1)))
        # Filtering semantics: first day included, next session's first day out.
        self.assertTrue(start <= date(2026, 4, 1) < end)
        self.assertTrue(start <= date(2027, 3, 31) < end)
        self.assertFalse(start <= date(2027, 4, 1) < end)
        self.assertFalse(start <= date(2026, 3, 31) < end)

    def test_years_in_frame_are_newest_first(self):
        df = pd.DataFrame({"exam_date": [
            "2025-12-10", "2026-01-05", "2026-11-20", "2027-05-01"]})
        self.assertEqual(academic_years_in(df),
                         ["2027-28", "2026-27", "2025-26"])
        self.assertEqual(academic_years_in(pd.DataFrame()), [])

    def test_filter_by_year_selects_april_to_april_window(self):
        df = pd.DataFrame({"exam_date": [
            "2025-12-10", "2026-01-05", "2026-11-20", "2027-05-01"]})
        scoped = filter_by_year(df, "2026-27")
        self.assertEqual(scoped["exam_date"].tolist(), ["2026-11-20"])
        self.assertEqual(len(filter_by_year(df, "All years")), 4)
        self.assertTrue(filter_by_year(df, "2024-25").empty)


if __name__ == "__main__":
    unittest.main()
