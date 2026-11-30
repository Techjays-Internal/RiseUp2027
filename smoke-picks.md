# DentalCare smoke picks

In the tester's own words, 2 Dec.

## Picks
1. Patient signs in and sees the Dashboard with the four summary cards and Activities section. (Journey 1; confirms the main patient landing page.) Writes: nothing.
2. Patient opens Progress Report and the page is visible. (Main patient workflow; confirms report access.) Writes: nothing.
3. Patient opens Patient Vault and the page is visible. (Patient records workflow; checks access to a key area.) Writes: nothing.
4. Patient opens Doctors / Search Doctors and the search page is visible. (Main app navigation; confirms provider search is reachable.) Writes: nothing.
5. Patient opens Educate and Documents and the page is visible. (Patient resources workflow; confirms access to educational materials.) Writes: nothing.
6. Patient opens the messaging area and can view the page without sending a message. (Patient communication workflow; checks access.) Writes: nothing.
7. Doctor (Admin) signs in and opens the Referrals page, confirming the referral list or its empty state is visible. (Journey 2: "This gives the referral journey smoke coverage without creating or sending a referral.") Writes: nothing. Second role.

## Left out
- Creating or sending a referral: writes data; waiting for DM approval.
- Creating or sending a virtual evaluation: writes data; waiting for DM approval.
- Sending messages, uploading documents, or changing patient information: writes data; not read-only.
- Full form validation, detailed search/filter combinations, and report downloads: broader regression or deeper workflow testing, not the first 10-minute smoke pack.
- Provider names: never used in tests or reports (decision of 2 Dec).

## After coaching
- Removed "Patient opens the Referrals page" and "Patient opens Virtual Evaluations": "those pages are not in the Patient menu." The referral and virtual evaluation workflows "should be tested from a Doctor or Practice Staff account."
- Added pick 7 (Doctor (Admin), Referrals, read-only), so journey 2 has a smoke test. The Doctor (Admin) account goes in `.env` in Part 3.
- 3 Dec, after the mutation check: doctors: "strengthen — check meaningful provider-card content without asserting provider names". patient-vault, educate-documents, messages, progress-report, referrals-page.role2: "keep as is for today; note for later that … row content needs validation when a safe test row is available."
- Journey 3 (virtual evaluation): no pick yet; to add after the Doctor account is set up, read-only until the DM approves the write list.
