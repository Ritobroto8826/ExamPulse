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
            grid=report_card.marks_grid(sample_scores()),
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
        # Marks grid, personal best and grade letter are present.
        self.assertIn("Marks — every test", doc)
        self.assertIn("mg-best", doc)
        self.assertIn("Subject grade", doc)
        self.assertIn("Personal best", doc)
        self.assertIn("90%", doc)


class MarksGridTests(unittest.TestCase):
    def test_one_row_per_test_with_best_and_averages(self):
        grid = report_card.marks_grid(sample_scores())
        self.assertEqual(grid["subjects"], ["Mathematics"])
        self.assertEqual(len(grid["rows"]), 2)              # two exams
        self.assertEqual(grid["rows"][0]["scores"]["Mathematics"], 50.0)
        self.assertEqual(grid["rows"][1]["scores"]["Mathematics"], 90.0)
        self.assertEqual(grid["best"]["Mathematics"], 90.0)
        self.assertEqual(grid["subject_avgs"]["Mathematics"], 70.0)
        self.assertEqual(grid["overall"], 70.0)

    def test_grade_bands(self):
        for score, expected in ((95, "A+"), (90, "A+"), (89.9, "A"),
                                (80, "A"), (72, "B"), (70, "B"),
                                (61, "C"), (60, "C"), (30, "D"),
                                (None, "—")):
            self.assertEqual(report_card.grade(score), expected, score)

    def test_grid_html_highlights_best_and_adds_grade_footer(self):
        out = report_card.marks_grid_html(report_card.marks_grid(sample_scores()))
        self.assertIn("mg-best", out)                       # 90 cell is gold
        self.assertIn(">90<", out)
        self.assertIn("Subject grade", out)
        self.assertIn("mg-grade", out)
        self.assertNotIn("mg-best", out.replace(
            f'class="mg-num mg-best">{90}<', "", 1))        # only one gold cell

    def test_personal_best_picks_the_top_cell(self):
        grid = report_card.marks_grid(sample_scores())
        best = report_card.personal_best(grid)
        self.assertEqual(best["score"], 90.0)
        self.assertEqual(best["subject"], "Mathematics")
        html_out = report_card.personal_best_html(best)
        self.assertIn("Personal best", html_out)
        self.assertIn("90%", html_out)

    def test_empty_frame_degrades_gracefully(self):
        empty = report_card.marks_grid(pd.DataFrame())
        self.assertEqual(empty["rows"], [])
        self.assertIsNone(report_card.personal_best(empty))
        self.assertIn("No tests recorded",
                      report_card.marks_grid_html(empty))
        self.assertEqual(report_card.personal_best_html(None), "")
        self.assertEqual(report_card.grade(None), "—")


if __name__ == "__main__":
    unittest.main()
