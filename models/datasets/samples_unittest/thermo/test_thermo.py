import unittest

from thermo import average, c_to_f, comfort, f_to_c


class ThermoTest(unittest.TestCase):
    def test_freezing_point(self):
        self.assertEqual(c_to_f(0), 32.0)

    def test_body_temperature(self):
        self.assertEqual(c_to_f(37), 98.6)
        self.assertEqual(f_to_c(98.6), 37.0)

    def test_comfort_bands(self):
        self.assertEqual(comfort(10), "cold")
        self.assertEqual(comfort(22), "ok")
        self.assertEqual(comfort(30), "hot")

    def test_average(self):
        self.assertAlmostEqual(average([20.0, 21.5, 22.0]), 21.17, places=2)

    def test_average_needs_readings(self):
        with self.assertRaises(ValueError):
            average([])


if __name__ == "__main__":
    unittest.main()
