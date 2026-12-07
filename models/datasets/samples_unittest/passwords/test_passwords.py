import unittest

import passwords


class PasswordRulesTest(unittest.TestCase):
    def test_short_password_scores_low(self):
        self.assertEqual(passwords.score("abc"), 0)

    def test_long_mixed_password(self):
        self.assertEqual(passwords.score("Correct-Horse-9"), 5)

    def test_is_strong(self):
        self.assertTrue(passwords.is_strong("Tr0ub4dor&3xyz"))
        self.assertFalse(passwords.is_strong("password"))

    def test_problems_listed(self):
        self.assertEqual(passwords.problems("abc"), ["too short", "no digit"])

    def test_no_problems(self):
        self.assertEqual(passwords.problems("abcdefg1"), [])
