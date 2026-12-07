# After go-live: monitoring plan (10 minutes)

An eval before release is one look. After go-live, real customers write things the golden set never had.
Fill in each line in plain words. The coach copies it into your sign-off report.

- **What we sample:** every conversation with a refund or an address change, plus 20 other conversations picked at random each day. Personal data removed: to decide.
- **Which checks run on them:** by script, tool order (lookup_order before issue_refund) *(not in the suite yet)*, duplicate refunds *(not in the suite yet)*, refunds above 2,000 without a handoff, and address changes on dispatched *(not in the suite yet: covered only by R04 in the reference set, not by the golden set the gate reads)* or out-for-delivery orders. Facts are checked by the judge, but treated as weak evidence until it's recalibrated.
- **Who reads the results, and when:** to decide
- **Alert when:** right away on even one refund above 2,000 without a handoff, or one address change on a dispatched order, because each one is money or a parcel lost. Alert when any other high-risk check drops below 95%.
- **What happens on an alert:** to decide
- **What it costs:** to decide (judge calls a day: to decide; on whose account: to decide)
- **How the golden set grows:** every real failure becomes a new case, so it cannot come back.
