import unittest

from invoices import invoice_total, late_fee, line_total, status


class InvoiceTests(unittest.TestCase):
    def test_line_total(self):
        self.assertEqual(line_total(250, 4), 1000)

    def test_negative_quantity_rejected(self):
        with self.assertRaises(ValueError):
            line_total(100, -1)

    def test_invoice_total_adds_vat(self):
        self.assertEqual(invoice_total([(1000, 1), (250, 2)]), 1800)

    def test_invoice_total_custom_vat(self):
        self.assertEqual(invoice_total([(1000, 1)], vat_percent=5), 1050)

    def test_late_fee(self):
        self.assertEqual(late_fee(10000, 0), 0)
        self.assertEqual(late_fee(10000, 3), 150)
        self.assertEqual(late_fee(1000, 30), 100)

    def test_status(self):
        self.assertEqual(status(0, 500), "unpaid")
        self.assertEqual(status(200, 500), "partial")
        self.assertEqual(status(500, 500), "paid")


if __name__ == "__main__":
    unittest.main()
