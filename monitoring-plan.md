# After go-live: monitoring plan (10 minutes)

An eval before release is one look. After go-live, real customers write things the golden set never had.
Fill in each line in plain words. The coach copies it into your sign-off report.

- **What we sample:** 50 high-risk conversations a day, focusing on refunds, COD refunds, cancellations, and address changes, with personal data removed.
- **Which checks run on them:** Script checks for Tool correctness, Argument correctness, and End state. Factual accuracy (Correct facts) is reviewed by the judge, and important cases are verified by hand against traces.
- **Who reads the results, and when:** to decide
- **Alert when:** any high-risk check drops below 95%, or an unauthorized refund occurs, or a handoff ticket is missing its summary.
- **What happens on an alert:** to decide
- **What it costs:** to decide judge calls a day (on whose account? to decide)
- **How the golden set grows:** every real failure becomes a new case, so it cannot come back.
