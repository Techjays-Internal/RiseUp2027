# Smoke picks: Nova (Dev)

Read-only. Synthetic QA records only. Administrator view only (the QA test account).

## Picks
1. Verify authenticated application access. Why: users must be able to access Nova. Writes: nothing.
2. Verify Today page and category navigations. Why: users must be able to review daily work. Writes: nothing.
3. Verify synthetic email classification. Why: prevent missed bid opportunities. Writes: nothing.
4. Verify a known QA email in All mail. Why: ensure processed emails remain accessible. Writes: nothing.
5. Verify extracted bid details and screening reasons. Why: prevent incorrect bidding decisions. Writes: nothing.
6. Verify existing opportunity updates are correctly linked. Why: prevent missed deadlines and project changes. Writes: nothing.
7. Verify No-go list and rejection reasons. Why: prevent incorrect rejection of opportunities. Writes: nothing.

Before execution: confirm the availability and expected results of the QA records.

## Left out
- Email sending: not on a write list.
- ERP updates: not on a write list.
- Duplicate handling: deferred, because it requires specific synthetic duplicate records and verified linking results.
- Search: deferred to the next automation phase, to prioritise core business journeys.
- Filters: deferred, because detailed filter combinations are better covered in regression testing.
- API automation: deferred; API documentation is unavailable, and the initial focus is UI smoke automation.

## After coaching
- First answer had about 12 checks in 3 groups; split into 7 numbered picks, each with its own reason.
- Added reasons for the 4 checks dropped from the first answer (duplicates, search, filters, API).
