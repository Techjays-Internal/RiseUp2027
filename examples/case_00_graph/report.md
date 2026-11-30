# ITC reconciliation: Kaveri Packaging Pvt Ltd, 2026-10

Engine `graph` · model `claude` · stop: **completed** · 5 model calls · 6 tool calls · 36,925+1,287 tokens · 22.3s

## ITC position

| | Amount |
|---|---:|
| ITC in books | ₹61,650.00 |
| **Safe to claim now** | **₹40,050.00** |
| At risk (chase suppliers) | ₹14,400.00 |
| Claim next period (filed late) | ₹0.00 |
| Not claimable (duplicate entries) | ₹7,200.00 |
| In GSTR-2B but missing in books | ₹0.00 |

## Rows that need attention

| Row | Supplier | Invoice | ITC | Decision | Linked | Action | Evidence |
|---|---|---|---:|---|---|---|---|
| B02 | Hosur Pallets & Crates | INV-0042 | ₹9,000.00 | TYPO_MATCH | G05 | Claim; correct the books entry | Same GSTIN, serial 42, amount and date; INV-0042 vs INV-042 format difference. |
| B03 | Deccan Inks & Coatings | INV-2210 | ₹12,600.00 | NOT_FILED |  | Hold; chase supplier | Only next-period candidate DIC/532 is a different invoice (different serial and amount); not in either 2B. |
| B04 | Coimbatore Steel Strapping | INV-0310 | ₹5,400.00 | VALUE_MISMATCH | G03 | Claim the lower ITC; ask supplier to amend | Same invoice INV-0310 but books taxable 30,000 vs 2B 20,000. |
| B06 | Bharat Adhesives | INV-0907 | ₹7,200.00 | DUPLICATE_IN_BOOKS | B05 | Delete the duplicate entry | G01 already linked to B05 with the same invoice number INV-0907. |

3 other rows matched exactly and are not listed.

## Email drafts (not sent; review before sending)

**To:** accounts@deccaninkscoatings.example  
**Subject:** GST 2026-10: 1 invoice(s) need correction in your GSTR-1

```
Dear P. Venkat Rao,

While reconciling our purchases for 2026-10 with GSTR-2B, we found the following invoice(s) from Deccan Inks & Coatings (36AACCD5590R1ZY) that need your attention:

  - Invoice INV-2210 dated 12-10-2026, taxable ₹70,000.00, GST ₹12,600.00: not visible in our GSTR-2B.

Please upload or amend these in your next GSTR-1/IFF so that we can claim the input tax credit. Kindly reply once done, or let us know if our records are wrong.

Regards,
Accounts Team
Kaveri Packaging Pvt Ltd
```

**To:** accounts@coimbatoresteelstrapping.example  
**Subject:** GST 2026-10: 1 invoice(s) need correction in your GSTR-1

```
Dear K. Arumugam,

While reconciling our purchases for 2026-10 with GSTR-2B, we found the following invoice(s) from Coimbatore Steel Strapping (33AAGFC2218M1ZM) that need your attention:

  - Invoice INV-0310 dated 16-10-2026: our copy shows taxable ₹30,000.00 @ 18% (GST ₹5,400.00), your GSTR-1 shows taxable ₹20,000.00 @ 18% (GST ₹3,600.00). Please amend.

Please upload or amend these in your next GSTR-1/IFF so that we can claim the input tax credit. Kindly reply once done, or let us know if our records are wrong.

Regards,
Accounts Team
Kaveri Packaging Pvt Ltd
```


## Agent's summary

ITC reconciliation for Kaveri Packaging Pvt Ltd, period 2026-10:
- Safe to claim now: ₹40,050.00 (of ₹61,650.00 books ITC)
- At risk: ₹14,400.00 (B03 Deccan Inks not filed; B04 Coimbatore Steel value mismatch)
- Claimable next period: ₹0.00
- Not claimable: ₹7,200.00 (B06 duplicate of B05)
- Books to fix: B02 invoice no. (INV-0042 vs INV-042 in 2B); delete duplicate B06; correct B04 value (books 30,000 vs 2B 20,000).
- Bills to collect: none (no unrecorded 2B rows, ₹0.00).
- Emails to review: 2 drafts (not sent), to Deccan Inks & Coatings (B03) and Coimbatore Steel Strapping (B04).
