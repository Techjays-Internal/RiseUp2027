# Plugging an extractor into VerdictIQ

VerdictIQ does not read PDFs. It checks **already extracted facts**: one folder per case, holding
JSON files that are plain dumps of the models in `src/verdictiq/models.py`. The loader is
`src/verdictiq/adapters/facts_json.py`. Any extractor plugs in by writing that folder. This can be
OCR plus templates, an IDP service such as Azure Document Intelligence, or an LLM extraction step.

This folder holds a worked example. It came from an integration QA exercise that mapped one
fictional invoice, extracted two ways, plus an ERP rate-card export.

| file | what it is |
|---|---|
| `raw/azure_invoice.json` | Azure Document Intelligence `prebuilt-invoice` result (with confidences and bounding boxes) |
| `raw/llm_invoice.json` | Free-form LLM extraction of the same invoice (strings, no pages, no contract reference) |
| `raw/erp_ratecard.csv` | ERP rate-card export: UN/LOCODE lanes, `40' HQ` / `20' Dry` codes, DD/MM/YYYY dates |
| `map_to_verdictiq.py` | The customer-side mapping layer: raw outputs → `invoice.json` + `contract.json` |

## Try it

Run these from the repo root:

```bash
python examples/extractors/map_to_verdictiq.py "$TMPDIR/azure_case" \
    --invoice azure examples/extractors/raw/azure_invoice.json \
    --ratecard examples/extractors/raw/erp_ratecard.csv --csv-date-order DMY
verdictiq run --case "$TMPDIR/azure_case" --llm mock          # -> PASS

python examples/extractors/map_to_verdictiq.py "$TMPDIR/llm_case" \
    --invoice llm examples/extractors/raw/llm_invoice.json \
    --ratecard examples/extractors/raw/erp_ratecard.csv --csv-date-order DMY
verdictiq run --case "$TMPDIR/llm_case" --llm mock            # R6 fails: no contract reference
```

The script prints every judgement call it made (`JUDGEMENT Jn`) and every inconsistency it found
(`WARNING`). Use any writable folder in place of `$TMPDIR`.

## The mapping contract

A case folder must contain:

| file | model | required |
|---|---|---|
| `invoice.json` | `Invoice` (with `lines: list[InvoiceLine]`) | yes |
| `contract*.json` | `Contract` (with `rates: list[RateLine]`) | 0..n |
| `amendment_*.json` | `Amendment` | 0..n |
| `credit_note_*.json` | `CreditNote` | 0..n |
| `ledger.json` | `list[LedgerEntry]` (invoices already processed, for the duplicate check) | optional |

The values must have these types:

- Dates are ISO `YYYY-MM-DD`.
- Money values are plain numbers, with no currency symbols or thousands separators.
- `currency` is an ISO 4217 code.
- `lane` and `service` are strings. VerdictIQ normalises case, spaces, dashes and arrows
  (`Chennai - Rotterdam`, `CHENNAI→ROTTERDAM`). It does **not** translate codes. `INMAA-NLRTM` and
  `CHENNAI-ROTTERDAM` are different lanes to VerdictIQ, so the mapper must emit the same names the
  contract uses.

## Judgement calls the mapper has to make today

These cannot be worked out from the data. They are customer configuration and should live in the
mapper, not in VerdictIQ.

1. **Equipment codes.** Extractors and ERPs write `40'HC`, `40' HQ`, `40HQ`, `20'`, `20' Dry`,
   `20' GP`. The mapper maps them to one vocabulary (`40HC`, `40GP`, `20GP`). A bare `20'` or
   `40'` is *assumed* to be dry/GP, which is a guess.
2. **Port names vs UN/LOCODEs.** The rate card says `Chennai (INMAA)`, the invoice says `CHENNAI`.
   A LOCODE → city table (`LOCODE` in the script) makes them match.
3. **Date order.** `01/02/2026` is ambiguous. The mapper refuses to guess: pass
   `--csv-date-order DMY|MDY`. Ambiguous values are logged. (Azure already returns ISO dates, read
   with the document locale.)
4. **Currency symbol.** `$` could mean USD, SGD, AUD or CAD. The script assumes USD and logs it.
   Prefer an explicit code (`USD 5,197.50`, Azure `currencyCode`). If the invoice and contract
   currencies differ, VerdictIQ returns NEEDS_REVIEW.
5. **Free-text lanes.** Both extractors put lane, equipment and quantity inside the line
   description (`Ocean freight CHENNAI to ROTTERDAM 2x20'`). The mapper parses the description
   with a regex and warns when the quantity in the text differs from the quantity column.
6. **Missing contract number.** The LLM extraction found no contract reference, so
   `contract_number` is `None`. R6 then fails, and the invoice is matched to the vendor's only
   contract, if there is exactly one. Azure put the reference in `PurchaseOrder` with low
   confidence (0.61). The mapper uses it and logs that it did.
7. **Rate-card gaps.** The CSV has no contract number, vendor, buyer, clause, page or currency.
   These come from config or are made up (`ERP rate card row N`). Different validity per row is
   collapsed into one contract term.
8. **Confidence and position are dropped.** Field confidences, the bounding box, and pages for
   LLM output are lost today. The `Invoice` model has nowhere to put them.

## Recommended future integration contract

Point 8 is the important gap. Today a low-confidence OCR misread (for example 2,150 read as 2,750)
becomes a confident `MISMATCH`. The recommended contract wraps every extracted field:

```json
"rate": {
  "value": 2150.0,
  "raw": "$2,150.00",
  "confidence": 0.934,
  "status": "extracted",
  "page": 1,
  "bbox": [0.5, 3.0, 7.9, 3.0, 7.9, 3.2, 0.5, 3.2]
}
```

- `value` is the normalised value. VerdictIQ rules use only this.
- `raw` is the text as printed, shown in evidence.
- `confidence` is the extractor's score from 0 to 1.
- `status` is one of `extracted | inferred | defaulted | missing`. For example, a page that was
  asserted, or a currency that was assumed from `$`.
- `page` and `bbox` let a reviewer jump to the exact spot in the PDF.

Policy: if a rule **fails** and any field it used is below a confidence threshold (for example
0.8), or has status `inferred` or `defaulted`, the verdict becomes **NEEDS_REVIEW**, with the cause
"possible extraction error" and the field listed. It is not MISMATCH. High-confidence failures stay
MISMATCH. Passing checks are not affected.

Until that exists, a mapper should at least keep the raw extractor output next to the case folder,
so a reviewer can trace each value back to it.

All companies, invoice numbers and contract numbers in these samples are fictional.
