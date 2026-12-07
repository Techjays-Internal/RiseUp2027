# My monitoring choices (W2D5)

1. Sample: every conversation that calls issue_refund or change_address, plus 30 random others a day, with any customer complaint or handoff added on top.
2. Checks: tools, inputs and end state by script on every sampled conversation, including any issue_refund call on a cancel or status chat. Reply facts by the judge, with 10 of its scores hand-checked each week, because it agreed with me on only 5 of 8.
3. Alert: at once on any forbidden tool call or wrong refund amount, even a single one. Otherwise when a high-risk check drops below 95% on a day, or any check drops 5 points below last week.
