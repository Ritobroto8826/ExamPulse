"""Reproduce the production AttributeError in the Teacher's remarks block.

Production differences vs the existing UI test:
  * a remark row already exists when the page first renders (seed runs with a
    non-empty saved value, not None)
  * the user navigates away and back (session state survives, widgets
    re-register)
  * the user switches students (the _rc_loaded_for guard re-seeds rc_remark
    AFTER the widget already exists in session state)
"""
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from cloud import CloudClient
from fake_cloud import FakeCloud
from settings import Settings

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Settings("https://project.example.test",
                  "sb_publishable_unit_tests_only", "https://app.example.test")


def submit(at, form):
    next(b for b in at.button if f"FormSubmitter:{form}-" in str(b.key)).click()
    at.run()


def login(at, email, password):
    next(x for x in at.text_input if x.label == "Email address").set_value(email)
    next(x for x in at.text_input if x.label == "Password").set_value(password)
    submit(at, "login_form")


class RemarksReproTest(unittest.TestCase):
    def _app(self, fake):
        return patch("settings.load_settings", return_value=CONFIG), \
               patch("auth.load_settings", return_value=CONFIG), \
               patch("auth.CloudClient",
                     side_effect=lambda settings, access_token="": CloudClient(
                         settings, access_token, fake.transport))

    def _open_report_cards(self, at):
        at.radio(key="nav").set_value("🎓 Report Cards")
        at.run()
        self.assertFalse(at.exception, msg=str(at.exception))

    def test_existing_remark_first_render(self):
        """A saved remark exists before the page ever renders."""
        fake = FakeCloud(populated=True)
        fake.remarks.append({"id": 1, "student_id": fake.students[0]["id"],
                             "academic_year": "2026-27",
                             "remark": "Pre-existing teacher note.",
                             "updated_at": "2026-11-01T00:00:00+00:00"})
        p1, p2, p3 = self._app(fake)
        with p1, p2, p3:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            self.assertFalse(at.exception, msg=str(at.exception))
            login(at, "staff@example.test", "staff-only-test-passphrase")
            self.assertFalse(at.exception, msg=str(at.exception))
            self._open_report_cards(at)
            self.assertEqual(at.text_area(key="rc_remark").value,
                             "Pre-existing teacher note.")

    def test_navigate_away_and_back(self):
        """Session state survives a page switch; widgets re-register."""
        fake = FakeCloud(populated=True)
        fake.remarks.append({"id": 1, "student_id": fake.students[0]["id"],
                             "academic_year": "2026-27",
                             "remark": "Kept across navigation.",
                             "updated_at": "2026-11-01T00:00:00+00:00"})
        p1, p2, p3 = self._app(fake)
        with p1, p2, p3:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            self.assertFalse(at.exception, msg=str(at.exception))
            login(at, "staff@example.test", "staff-only-test-passphrase")
            self.assertFalse(at.exception, msg=str(at.exception))
            self._open_report_cards(at)
            # Leave and come back — the guard should skip the re-seed.
            # format_func is `page.partition(" ")[2]`, so pass the raw option:
            # a bare "Dashboard" would format to "" and miss the options list.
            at.radio(key="nav").set_value("📊 Dashboard")
            at.run()
            self.assertFalse(at.exception, msg=str(at.exception))
            self._open_report_cards(at)
            self.assertEqual(at.text_area(key="rc_remark").value,
                             "Kept across navigation.")

    def test_saved_truthy_non_dict(self):
        """If get_student_remark returns a truthy non-dict, (saved or {}).get
        raises AttributeError — the exact crash signature."""
        fake = FakeCloud(populated=True)
        p1, p2, p3 = self._app(fake)
        with p1, p2, p3:
            with patch("database.get_student_remark",
                       return_value="unexpected-string-row"):
                at = AppTest.from_file(str(ROOT / "app.py"),
                                       default_timeout=30).run()
                self.assertFalse(at.exception, msg=str(at.exception))
                login(at, "staff@example.test", "staff-only-test-passphrase")
                self.assertFalse(at.exception, msg=str(at.exception))
                self._open_report_cards(at)
                self.assertFalse(at.exception,
                                 msg="CRASHED: " + str(at.exception))

    def test_remark_null_in_row(self):
        """A row whose remark key is present but null → .get returns None
        (not the default), seeding rc_remark with None."""
        fake = FakeCloud(populated=True)
        fake.remarks.append({"id": 1, "student_id": fake.students[0]["id"],
                             "academic_year": "2026-27",
                             "remark": None,
                             "updated_at": "2026-11-01T00:00:00+00:00"})
        p1, p2, p3 = self._app(fake)
        with p1, p2, p3:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            self.assertFalse(at.exception, msg=str(at.exception))
            login(at, "staff@example.test", "staff-only-test-passphrase")
            self.assertFalse(at.exception, msg=str(at.exception))
            self._open_report_cards(at)
            self.assertFalse(at.exception,
                             msg="CRASHED: " + str(at.exception))

    def test_switch_students_reseeds_existing_widget(self):
        """_rc_loaded_for mismatches → the seed writes rc_remark after the
        text_area widget already exists in session state from a prior run."""
        fake = FakeCloud(populated=True)
        fake.add_student("uid-student-two", "Zara Khan", "Evening",
                         "zara@example.test", class_level=10)
        sid_a, sid_b = fake.students[0]["id"], fake.students[1]["id"]
        fake.remarks.append({"id": 1, "student_id": sid_a,
                             "academic_year": "2026-27",
                             "remark": "Note for A.",
                             "updated_at": "2026-11-01T00:00:00+00:00"})
        fake.remarks.append({"id": 2, "student_id": sid_b,
                             "academic_year": "2026-27",
                             "remark": "Note for B.",
                             "updated_at": "2026-11-02T00:00:00+00:00"})
        p1, p2, p3 = self._app(fake)
        with p1, p2, p3:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            self.assertFalse(at.exception, msg=str(at.exception))
            login(at, "staff@example.test", "staff-only-test-passphrase")
            self.assertFalse(at.exception, msg=str(at.exception))
            self._open_report_cards(at)
            self.assertEqual(at.text_area(key="rc_remark").value, "Note for A.")
            labels = at.selectbox(key="rc_pick").options
            # Pick the other student.
            other = next(lbl for lbl in labels if lbl.startswith(
                next(s["name"] for s in fake.students
                     if s["id"] == sid_b)))
            at.selectbox(key="rc_pick").set_value(other)
            at.run()
            self.assertFalse(at.exception, msg=str(at.exception))
            self.assertEqual(at.text_area(key="rc_remark").value, "Note for B.")


if __name__ == "__main__":
    unittest.main()
