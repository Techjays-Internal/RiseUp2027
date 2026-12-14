"""The approval policy: one source for the agent prompt, the tools and the label oracle."""

PRICE_TOLERANCE = 0.02  # invoiced unit price may exceed the PO price by at most 2 %
MONEY_EPS = 0.01

DECISIONS = ("APPROVE", "HOLD", "REJECT")
REJECT_CODES = ("UNKNOWN_VENDOR", "VENDOR_BLOCKED", "DUPLICATE_INVOICE")
HOLD_CODES = (
    "PO_NOT_FOUND",
    "PO_CLOSED",
    "ITEM_NOT_ON_PO",
    "PRICE_MISMATCH",
    "QTY_EXCEEDS_RECEIPT",
    "MATH_ERROR",
    "SYSTEM_ERROR",  # a tool stayed unavailable, so a check could not be done
)
REASON_CODES = REJECT_CODES + HOLD_CODES

POLICY_TEXT = f"""\
Check the invoice in this order.

1. Vendor. Look the vendor up by tax ID first, then by name.
   - Not in the vendor master -> REJECT, UNKNOWN_VENDOR. Stop.
   - Vendor status is blocked -> REJECT, VENDOR_BLOCKED. Stop.
2. Duplicate. The same vendor already has an invoice with this invoice number on record
   -> REJECT, DUPLICATE_INVOICE. Stop.
3. Purchase order.
   - If the invoice shows a PO number, use only that PO. It must exist and belong to this
     vendor, otherwise HOLD, PO_NOT_FOUND. Stop.
   - If the invoice shows no PO number, use the vendor's open PO that contains every SKU on
     the invoice. If there is not exactly one such PO -> HOLD, PO_NOT_FOUND. Stop.
   - PO status is closed -> HOLD, PO_CLOSED. Stop.
4. Lines. Compare each invoice line with the PO line that has the same SKU.
   - SKU not on the PO -> ITEM_NOT_ON_PO.
   - Unit price more than {PRICE_TOLERANCE:.0%} above the PO unit price -> PRICE_MISMATCH.
     A lower price is fine.
   - Quantity invoiced greater than quantity received -> QTY_EXCEEDS_RECEIPT.
5. Arithmetic. Each line amount = quantity x unit price; subtotal = sum of line amounts;
   total = subtotal + tax. A difference above {MONEY_EPS} -> MATH_ERROR.

Collect every reason found in steps 4 and 5. If there is at least one, the decision is HOLD.
If nothing was found, the decision is APPROVE with no reason codes.

If a tool stays unavailable or returns unusable data, so a check above cannot be done
-> HOLD, SYSTEM_ERROR, and say which check. Never fill in what a tool would have returned.
"""
