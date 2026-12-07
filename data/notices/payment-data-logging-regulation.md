From: Compliance Bulletin <bulletin@dpra.example>
Subject: New rule: payment credentials must not be written to logs (effective 1 April 2027)

(Synthetic regulation for this project: the "Digital Payments Regulatory Authority" is fictional.)

From 1 April 2027, any application that processes digital payments must not write payment
credentials to application logs, analytics events or error reports.

Payment credentials include: full card numbers, CVV, and payment tokens or payment
sources issued by a payment provider (for example a value used as the `source` or
`payment_method` of a charge).

Logging an order id, booking reference or amount is allowed.

Non-compliant systems must be fixed and any stored logs containing credentials purged.
