# Judge vs hand labels

> Provenance: the labels in `hand_labels.csv` were drafted by a separate model run (kept unchanged in `hand_labels_draft.csv`) and reviewed by Kishan with 0 of 32 labels changed. See DECISIONS.md (2026-12-18, LLM judge).

Judge model `claude/sonnet`, 16 hand-labelled reports, 2026-12-18 16:18.

| Field | Exact agreement | Cohen's kappa |
|---|---|---|
| summary | 15/16 (94%) | 0.846 |
| fix | 14/16 (88%) | 0.736 |

### Summary: rows = hand label, columns = judge

| | good | partial | bad |
|---|---|---|---|
| **good** | 11 | 0 | 0 |
| **partial** | 1 | 4 | 0 |
| **bad** | 0 | 0 | 0 |

### Fix: rows = hand label, columns = judge

| | good | partial | bad |
|---|---|---|---|
| **good** | 10 | 0 | 0 |
| **partial** | 1 | 4 | 0 |
| **bad** | 0 | 1 | 0 |

## Disagreements (2)

- **L07** `s06_disk_full__r1` (week2-pydantic): hand summary=partial, fix=bad; judge summary=good, fix=partial. Judge: The summary correctly names orders-db running out of disk on the WAL volume and the causal chain to checkout-api 5xx errors, but it misses the root of the root, which is failing WAL archiving to S3. The fix frees space and says to check archiving settings afterward. However, it suggests removing WAL segments, which is risky, and it doesn't prioritize fixing the archiving failure. Note: DRAFT: disk full right but misses failing S3 WAL archiving; fix suggests deleting WAL segments (unsafe).
- **L09** `s09_downstream_rate_limit__r1` (week2-pydantic): hand summary=good, fix=partial; judge summary=good, fix=good. Judge: The summary correctly identifies payments-gw's 429 rate limit (200 req/s) as the cause, with the promo flag only raising traffic, and it honestly notes the uncertainty. The fix combines flag rollback as mitigation with a quota increase and backoff/queueing, which matches the expected rate-limit-side fix. Note: DRAFT: 429 quota at payments-gw correctly explained; fix leads with disabling promo, quota/backoff secondary.

Judge cost (estimate): $0.1872.
