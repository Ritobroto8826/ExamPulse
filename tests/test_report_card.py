"""Score-card generator: saved remarks, focus chapters, position, HTML output."""
import unittest

import httpx
import pandas as pd

from cloud import CloudClient, CloudError
from fake_cloud import FakeCloud, TEACHER_ID, STUDENT_ID
from settings import Settings
import report_card
from curriculum import CURRICULUM

CONFIG = Settings("https://project.example.test",
                  "sb_publishable_unit_tests_only", "https://app.example.test")


def client_for(fake: FakeCloud, uid: str) -> CloudClient:
    return CloudClient(CONFIG, "token-" + uid, httpx.MockTransport(fake.handle))


def sample_scores() -> pd.DataFrame:
    # Class 10 Mathematics: chapter 1 weak (50%), chapter 2 strong (90%);
    # everything else in the curriculum is untested.
    chapters = CURRICULUM[10]["Mathematics"]
    return pd.DataFrame([
        {"student_id": 1, "class_level": 10, "subject": "Mathematics",
         "topic": chapters[0], "score": 50.0, "exam_id": 1,
         "exam_date": "2026-05-01"},
        {"student_id": 1, "class_level": 10, "subject": "Mathematics",
         "topic": chapters[1], "score": 90.0, "exam_id": 2,
         "exam_date": "2026-06-01"},
    ])


class RemarkPersistenceTests(unittest.TestCase):
    def test_teacher_saves_and_reads_remark(self):
        fake = FakeCloud(populated=True)
        teacher = client_for(fake, TEACHER_ID)
        teacher.rpc("save_student_remark",
                    {"p_student_id": 1, "p_academic_year": "2026-27",
                     "p_remark": "Great improvement this term."})
        rows = teacher.rows("student_remarks",
                            {"select": "remark,updated_at",
                             "student_id": "eq.1",
                             "academic_year": "eq.2026-27"})
        self.assertEqual(rows[0]["remark"], "Great improvement this term.")

    def test_empty_remark_clears_the_row(self):
        fake = FakeCloud(populated=True)
        teacher = client_for(fake, TEACHER_ID)
        teacher.rpc("save_student_remark",
                    {"p_student_id": 1, "p_academic_year": "2026-27",
                     "p_remark": "temp"})
        teacher.rpc("save_student_remark",
                    {"p_student_id": 1, "p_academic_year": "2026-27",
                     "p_remark": ""})
        rows = teacher.rows("student_remarks",
                            {"student_id": "eq.1",
                             "academic_year": "eq.2026-27"})
        self.assertEqual(rows, [])

    def test_students_cannot_save_or_read_remarks(self):
        fake = FakeCloud(populated=True)
        teacher = client_for(fake, TEACHER_ID)
        teacher.rpc("save_student_remark",
                    {"p_student_id": 1, "p_academic_year": "2026-27",
                     "p_remark": "Teacher eyes only"})
        student = client_for(fake, STUDENT_ID)
        with self.assertRaises(CloudError) as raised:
            student.rpc("save_student_remark",
                        {"p_student_id": 1, "p_academic_year": "2026-27",
                         "p_remark": "sneaky"})
        self.assertEqual(raised.exception.status, 403)
        self.assertEqual(student.rows("student_remarks", {}), [])


class FocusChapterTests(unittest.TestCase):
    def test_weak_chapters_only(self):
        focus = report_card.focus_chapters(sample_scores(), 70)
        chapters = CURRICULUM[10]["Mathematics"]
        weak_topics = [w["topic"] for w in focus]
        self.assertEqual(weak_topics, [chapters[0]])       # 50% < 70%
        self.assertNotIn(chapters[1], weak_topics)        # tested at 90%
        # Never-tested curriculum chapters are deliberately excluded.
        self.assertNotIn(chapters[2], weak_topics)
        self.assertEqual(focus[0]["avg"], 50.0)

    def test_group_by_subject_orders_weakest_first(self):
        weak = [
            {"subject": "Science", "topic": "Electricity", "avg": 65.0, "n": 2},
            {"subject": "Mathematics", "topic": "Algebra", "avg": 50.0, "n": 3},
            {"subject": "Mathematics", "topic": "Geometry", "avg": 58.0, "n": 1},
        ]
        blocks = report_card.group_by_subject(
            weak, {"Mathematics": 62.0, "Science": 71.0})
        self.assertEqual([b["subject"] for b in blocks],
                         ["Mathematics", "Science"])      # weakest subject first
        self.assertEqual([t["topic"] for t in blocks[0]["topics"]],
                         ["Algebra", "Geometry"])          # weakest topic first
        self.assertEqual(blocks[0]["avg"], 62.0)           # whole-subject context

        out = report_card.subject_cards_html(blocks, 70)
        self.assertIn("subj-card", out)
        self.assertIn("subj-name", out)
        self.assertIn("chip-work", out)                    # 50% is in the 40–59 band
        self.assertIn("No chapter is below the threshold",
                      report_card.subject_cards_html([], 70))

    def test_position_in_class_ranks_by_average(self):
        class_df = pd.DataFrame([
            {"student_id": 1, "score": 90.0},
            {"student_id": 2, "score": 60.0},
            {"student_id": 3, "score": 60.0},
        ])
        self.assertEqual(report_card.position_in_class(class_df, 1), (1, 3))
        rank, size = report_card.position_in_class(class_df, 3)
        self.assertIn(rank, (2, 3))   # ties resolve by index order
        self.assertEqual(size, 3)
        self.assertEqual(report_card.position_in_class(class_df, 99), (None, 3))


class HtmlOutputTests(unittest.TestCase):
    def test_html_contains_card_parts_and_escapes_remarks(self):
        doc = report_card.build_html(
            student_name="Rahul <script>alert(1)</script>",
            class_level=10, batch="Evening", email=None,
            year_label="2026-27", threshold=70, average=72.5, tests=4,
            rank=2, class_size=9, class_average=68.0,
            subjects=[{"subject": "Mathematics", "avg": 62.0,
                       "topics": [{"topic": "Quadratic Equations",
                                   "avg": 55.0, "n": 2}]}],
            remark="<b>Focus more</b>", figures_html="")
        self.assertNotIn("<script>alert(1)</script>", doc)     # name escaped
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", doc)
        self.assertNotIn("<b>Focus more</b>", doc)             # remark escaped
        self.assertIn("&lt;b&gt;Focus more&lt;/b&gt;", doc)
        self.assertIn("Quadratic Equations", doc)
        self.assertIn("72.5%", doc)
        self.assertIn("Offline · no sign-in", doc)
        self.assertIn("2026-27", doc)
        # Academic navy + muted gold identity, nested subject block.
        self.assertIn("#1E3A5F", doc)
        self.assertIn("#B8860B", doc)
        self.assertIn("subj-card", doc)
        self.assertIn("subj-avg", doc)
        # "Not yet tested" is gone.
        self.assertNotIn("Not yet tested", doc)
        self.assertNotIn("never tested", doc)


if __name__ == "__main__":
    unittest.main()
