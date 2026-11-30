"""Delete student: teacher removes marks + history + account; students denied."""
import unittest

import httpx

from cloud import CloudClient, CloudError
from fake_cloud import FakeCloud, TEACHER_ID, STUDENT_ID
from settings import Settings

CONFIG = Settings("https://project.example.test",
                  "sb_publishable_unit_tests_only", "https://app.example.test")


def client_for(fake: FakeCloud, uid: str) -> CloudClient:
    return CloudClient(CONFIG, "token-" + uid, httpx.MockTransport(fake.handle))


class DeleteStudentTests(unittest.TestCase):
    def test_teacher_delete_removes_marks_history_account_and_row(self):
        fake = FakeCloud(populated=True)
        fake.history.append({"id": 1, "student_id": 1, "class_level": 10,
                             "academic_year": "2026-27",
                             "recorded_date": "2026-11-30"})
        teacher = client_for(fake, TEACHER_ID)
        teacher.request("POST", "/functions/v1/manage-students",
                        body={"action": "delete", "student_id": 1})
        self.assertEqual(fake.students, [])
        self.assertEqual(fake.scores, [])
        self.assertEqual(fake.history, [])
        self.assertNotIn("student@example.test", fake.people)

    def test_students_cannot_delete(self):
        fake = FakeCloud(populated=True)
        student = client_for(fake, STUDENT_ID)
        with self.assertRaises(CloudError) as raised:
            student.request("POST", "/functions/v1/manage-students",
                            body={"action": "delete", "student_id": 1})
        self.assertEqual(raised.exception.status, 403)
        self.assertEqual(len(fake.students), 1)
        self.assertEqual(len(fake.scores), 1)


if __name__ == "__main__":
    unittest.main()
