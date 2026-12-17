"""Report Cards page renders and saves remarks end-to-end (teacher only)."""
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


class ReportCardsPageTest(unittest.TestCase):
    def test_report_page_renders_and_saves_remark(self):
        fake = FakeCloud(populated=True)
        # A weak chapter on two exams: the stock fixture's single 86 sits above
        # the threshold, so without this the subject cards never render.
        sid = fake.students[0]["id"]
        level10 = [t for t in fake.topics if t["class_level"] == 10]
        fake.exams.append({"id": 2, "name": "Mid term",
                           "exam_date": "2026-09-01", "kind": "Mid Term"})
        for eid, mark in ((1, 45), (2, 55)):
            fake.scores.append({"id": len(fake.scores) + 1, "student_id": sid,
                                "exam_id": eid, "subject_id": level10[0]["subject_id"],
                                "topic_id": level10[1]["id"], "score": mark,
                                "max_score": 100, "raw_score": None,
                                "raw_max": None})
        with patch("settings.load_settings", return_value=CONFIG), \
             patch("auth.load_settings", return_value=CONFIG), \
             patch("auth.CloudClient",
                   side_effect=lambda settings, access_token="": CloudClient(
                       settings, access_token, fake.transport)):
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            self.assertFalse(at.exception, msg=str(at.exception))
            login(at, "staff@example.test", "staff-only-test-passphrase")
            self.assertFalse(at.exception, msg=str(at.exception))
            at.radio(key="nav").set_value("🎓 Report Cards")
            at.run()
            self.assertFalse(at.exception, msg=str(at.exception))
            # format_func strips the emoji in displayed options.
            self.assertIn("Report Cards", at.radio(key="nav").options)
            self.assertTrue(at.selectbox(key="rc_pick"))
            self.assertTrue(at.text_area(key="rc_remark"))
            self.assertTrue(at.button(key="rc_save"))
            self.assertTrue(at.button(key="rc_print"))
            # One comparison graph (not two) and the share row rendered.
            self.assertIn("rc_progress", str(at.main))
            self.assertNotIn("rc_subject", str(at.main))
            self.assertNotIn("rc_trend", str(at.main))
            self.assertIn("Download score card", str(at.main))
            # Subject → topic blocks, and the "not yet tested" list is gone.
            blob = "\n".join(m.value for m in at.markdown)
            self.assertIn("subj-card", blob)
            self.assertIn("subj-avg", blob)
            self.assertIn("chip-work", blob)
            self.assertNotIn("Not yet tested", blob)
            # Marks grid: every test, gold best cell, grade footer, personal best.
            self.assertIn("mg-wrap", blob)
            self.assertIn("mg-best", blob)
            self.assertIn("Subject grade", blob)
            self.assertIn("Personal best", blob)
            # Save a remark through the real widget → fake RPC → fake store.
            at.text_area(key="rc_remark").set_value("Solid effort this term.")
            at.button(key="rc_save").click().run()
            self.assertFalse(at.exception, msg=str(at.exception))
            self.assertEqual(len(fake.remarks), 1)
            self.assertEqual(fake.remarks[0]["remark"],
                             "Solid effort this term.")
            self.assertEqual(at.text_area(key="rc_remark").value,
                             "Solid effort this term.")


if __name__ == "__main__":
    unittest.main()
