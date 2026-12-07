import unittest

from shopcart.pricing import apply_discount, with_tax


class PricingTest(unittest.TestCase):
    def test_discount_keeps_cents(self):
        self.assertEqual(apply_discount(19.99, 15), 16.99)

    def test_discount_zero(self):
        self.assertEqual(apply_discount(10.0, 0), 10.0)

    def test_tax(self):
        self.assertEqual(with_tax(10.0), 12.0)


if __name__ == "__main__":
    unittest.main()
