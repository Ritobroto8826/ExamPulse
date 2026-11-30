"""Promote all: one run per academic year, Class 10 graduates (owner rules)."""
import unittest

import httpx

from cloud import CloudClient, CloudError
from fake_cloud import FakeCloud, TEACHER_ID, STUDENT_ID
from settings import Settings

CONFIG = Settings("https://project.example.test",
                  "sb_publishable_unit_tests_only", "https://app.example.test")


def client_for(fake: FakeCloud, uid: str) -> CloudClient:
    token = "token-" + uid
    return CloudClient(CONFIG, token, httpx.MockTransport(fake.handle))


class PromoteTests(unittest.TestCase):
    def test_promote_moves_up_graduates_and_runs_once(self):
        fake = FakeCloud(populated=True)
        # Two extra students: one class 9 (moves), one class 10 (graduates).
        fake.add_student("10000000-0000-4000-8000-000000000010",
                         "Rohit Sen", "Class 9", "rohit@example.test",
                         class_level=9)
        fake.add_student("10000000-0000-4000-8000-000000000011",
                         "Nitu Roy", "Class 10", "nitu@example.test",
                         class_level=10)
        teacher = client_for(fake, TEACHER_ID)

        result = teacher.rpc("promote_all_students", {})
        self.assertTrue(result["promoted"])
        self.assertEqual(result["moved"], 1)      # class 9 -> 10
        self.assertEqual(result["graduated"], 2)  # both class 10s
        # Marks survive graduation; access does not.
        self.assertEqual(len(fake.scores), 1)
        active = [p for p in fake.profiles if p["role"] == "student" and p["active"]]
        self.assertEqual([p["display_name"] for p in active], ["Rohit Sen"])
        # Start-of-year history recorded for every promoted student.
        self.assertEqual(len(fake.history), 3)
        # Second run in the same academic year is refused with a reason.
        again = teacher.rpc("promote_all_students", {})
        self.assertFalse(again["promoted"])
        self.assertIn("already been promoted", again["reason"])

    def test_students_cannot_promote(self):
        fake = FakeCloud(populated=True)
        student = client_for(fake, STUDENT_ID)
        with self.assertRaises(CloudError) as raised:
            student.rpc("promote_all_students", {})
        self.assertEqual(raised.exception.status, 403)


if __name__ == "__main__":
    unittest.main()
