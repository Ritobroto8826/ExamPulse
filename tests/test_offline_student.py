"""Offline students: no account, but marks count everywhere (owner choice A)."""
import unittest

import httpx

from cloud import CloudClient, CloudError
from fake_cloud import FakeCloud, TEACHER_ID, STUDENT_ID
from settings import Settings

CONFIG = Settings("https://project.example.test",
                  "sb_publishable_unit_tests_only", "https://app.example.test")


def client_for(fake: FakeCloud, uid: str) -> CloudClient:
    return CloudClient(CONFIG, "token-" + uid, httpx.MockTransport(fake.handle))


class OfflineStudentTests(unittest.TestCase):
    def test_offline_student_is_created_without_email(self):
        fake = FakeCloud(populated=True)
        teacher = client_for(fake, TEACHER_ID)
        sid = teacher.rpc("add_offline_student",
                          {"p_name": "Offline One", "p_batch": "Evening",
                           "p_class_level": 9})
        self.assertEqual(sid, 2)
        created = next(s for s in fake.students if s["id"] == sid)
        self.assertIsNone(created["email"])
        self.assertEqual(created["class_level"], 9)

    def test_offline_student_appears_in_comparison(self):
        fake = FakeCloud(populated=True)
        teacher = client_for(fake, TEACHER_ID)
        teacher.rpc("add_offline_student",
                    {"p_name": "Offline One", "p_batch": "Evening",
                     "p_class_level": 9})
        rows = teacher.rpc("exam_comparison", {"p_exam_id": 1})
        names = [r["student_name"] for r in rows]
        self.assertIn("Test Student", names)
        self.assertIn("Offline One", names)
        offline = next(r for r in rows if r["student_name"] == "Offline One")
        self.assertIsNone(offline["score"])

    def test_promote_moves_offline_students_too(self):
        fake = FakeCloud(populated=True)
        teacher = client_for(fake, TEACHER_ID)
        teacher.rpc("add_offline_student",
                    {"p_name": "Offline One", "p_batch": "Evening",
                     "p_class_level": 9})
        result = teacher.rpc("promote_all_students", {})
        self.assertTrue(result["promoted"])
        # class 9 offline student moves up; history records all three students.
        offline = next(s for s in fake.students if s["name"] == "Offline One")
        self.assertEqual(offline["class_level"], 10)
        self.assertEqual(len(fake.history), 2)  # account student + offline one

    def test_students_cannot_add_offline_peers(self):
        fake = FakeCloud(populated=True)
        student = client_for(fake, STUDENT_ID)
        with self.assertRaises(CloudError) as raised:
            student.rpc("add_offline_student",
                        {"p_name": "Sneaky", "p_batch": "X", "p_class_level": 9})
        self.assertEqual(raised.exception.status, 403)
        self.assertEqual(len(fake.students), 1)


if __name__ == "__main__":
    unittest.main()
