# Freight rate card rules

This file is the human-written source of the rules, in plain English.
`rules.yaml` is the confirmed, machine-checkable version that the rule engine actually runs.
If the two disagree, fix the YAML and confirm it again.

- Each billed rate must not exceed the contracted rate for the same lane and service, allowing up to 1% rounding.
- Line amount must equal quantity × rate; invoice total must equal sum of lines plus tax (tolerance $1).
- Invoice number must not repeat for the same vendor.
- Invoice date must fall within the contract term.
- Invoice must reference a contract number.
- Vendor on the invoice must match the vendor on the contract.
- A newer amendment replaces the original rate from its effective date.
- The amended rate applies in both directions: if an amendment lowers the rate, billing the old (higher) rate is an overcharge.
- Invoice currency must match the contract currency.
- Invoice must have at least one valid line with non-negative finite rates and unique line ids (a negative quantity on a credit line is fine).
- A credit note reduces an overcharge: credit notes from the same vendor for this invoice number, with no line id or with this line's id, are added up and subtracted from the line's overcharge. If they cover it (to within 1.00), the line is explained; otherwise the rest remains an overcharge.
