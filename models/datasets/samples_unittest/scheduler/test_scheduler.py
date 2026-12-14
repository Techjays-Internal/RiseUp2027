import unittest

from scheduler import next_job, overdue, priority


class SchedulerTestCase(unittest.TestCase):
    def test_priority_levels(self):
        self.assertEqual(priority({"level": "high"}), 30)
        self.assertEqual(priority({"level": "low", "waited": 4}), 14)

    def test_waiting_is_capped(self):
        self.assertEqual(priority({"level": "normal", "waited": 50}), 29)

    def test_next_job(self):
        jobs = [{"name": "a", "level": "low", "waited": 9}, {"name": "b", "level": "normal"}]
        self.assertEqual(next_job(jobs), "b")

    def test_next_job_empty(self):
        self.assertIsNone(next_job([]))

    def test_overdue(self):
        jobs = [{"name": "x", "waited": 7}, {"name": "y", "waited": 2}, {"name": "w", "waited": 6}]
        self.assertEqual(overdue(jobs), ["w", "x"])
