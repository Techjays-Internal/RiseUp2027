import unittest

from units import fits, human, parse_size


class TestUnits(unittest.TestCase):
    def test_parse_kilobytes(self):
        self.assertEqual(parse_size("2KB"), 2048)

    def test_parse_fraction(self):
        self.assertEqual(parse_size(" 1.5 mb "), 1572864)

    def test_parse_unknown_unit(self):
        with self.assertRaises(ValueError):
            parse_size("12 parsecs")

    def test_human(self):
        self.assertEqual(human(512), "512B")
        self.assertEqual(human(3 * 1024 * 1024), "3.0MB")

    def test_fits(self):
        self.assertTrue(fits(["1MB", "512KB"], "2MB"))
        self.assertFalse(fits(["1GB", "1GB"], "1.5GB"))
