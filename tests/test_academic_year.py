"""Academic-year maths: the session runs 1 April -> 31 March (owner decision)."""
import unittest
from datetime import date

from database import academic_year, year_bounds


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


if __name__ == "__main__":
    unittest.main()
