import unittest

from shopcart.cart import cart_total


class CartTest(unittest.TestCase):
    def test_total_includes_tax(self):
        self.assertEqual(cart_total([5.0, 5.0]), 12.0)

    def test_empty_cart(self):
        self.assertEqual(cart_total([]), 0.0)


if __name__ == "__main__":
    unittest.main()
