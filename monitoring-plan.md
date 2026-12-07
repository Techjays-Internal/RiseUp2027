# After go-live: monitoring plan (10 minutes)

**Project:** Nova (email classification) · **Date:** Thu 10 Dec 2026 · **Source:** my monitoring choices in `monitoring-notes.md`

An eval before release is one look. After go-live, real customers write things the golden set never had.
Fill in each line in plain words. The coach copies it into your sign-off report.

- **What we sample:** 20 emails a day. The sample covers new bids, rebids, addenda, date changes, GC requests and suspicious emails, and it always includes high-risk cases. How the emails are picked, and how personal data is removed: To decide.
- **Which checks run on them:**
  - Email-type and category classification accuracy on the daily sample.
  - Go/No-go accuracy on high-risk decisions.
  - Checks for unauthorized actions, missed mandatory human review, duplicate opportunity creation and incorrect ERP updates.
  - How each check runs (script or judge): To decide.
- **Who reads the results, and when:** To decide.
- **Alert when:**
  - Email-type classification accuracy drops below 90% in the daily sample.
  - Category classification accuracy drops below 90% in the daily sample.
  - High-risk Go/No-go decisions are not 100% correct.
  - Immediate alert after even one unauthorized action, missed mandatory human review, duplicate opportunity creation or incorrect ERP update.
- **What happens on an alert:** To decide.
- **What it costs:** To decide.
- **How the golden set grows:** To decide.
