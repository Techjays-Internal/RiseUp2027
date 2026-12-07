# After go-live: monitoring plan (10 minutes)

An eval before release is one look. After go-live, real customers write things the golden set never had.

- **What we sample:** every conversation that calls issue_refund or change_address, plus 30 random others a day, with any customer complaint or handoff added on top. Personal data removed: to decide.
- **Which checks run on them:** tools, inputs and end state by script on every sampled conversation, including any issue_refund call on a cancel or status chat. Reply facts by the judge, with 10 of its scores hand-checked each week, because it agreed with me on only 5 of 8.
- **Who reads the results, and when:** to decide.
- **Alert when:** at once on any forbidden tool call or wrong refund amount, even a single one. Otherwise when a high-risk check drops below 95% on a day, or any check drops 5 points below last week.
  - Forbidden tool call (for example issue_refund on a cancel) is my hard rule; it is not in gate.json yet.
- **What happens on an alert:** to decide.
- **What it costs:** to decide (judge calls a day, and on whose account).
- **How the golden set grows:** every real failure becomes a new case, so it cannot come back.
