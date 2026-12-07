# Break test

Mistakes planted one at a time in a page that passes; the checker must fail the page and name the mistake.
Caught 22 of 22.

| Mistake planted | Page | Result | What the checker said |
|---|---|---|---|
| Change one amount (USD 9,020 to USD 9,200) | internal | caught | line 10: 9,200 is not in K:scope.asks_count, K:scope.asks_days, K:scope.asks_usd, K:scope.over_delegate_limit, M:mail/2026-11-05-hazmat-flag.md#m2, P:sow.md#9.2; use the number exactly as a cited source gives it, or cite the source that has it |
| Move a decide-by date (17 December 2026 to 18 December 2026) | internal | caught | line 27: 18 is not in K:decision.d1.decide_by, K:decision.d1.cost_per_week_usd, P:sow.md#5.1; use the number exactly as a cited source gives it, or cite the source that has it |
| Write the promise as a result (scheduling hours cut 35%) | internal | caught | line 22: "cut" writes a promised figure as a result; it has not happened yet |
| Drop the class from the estimate (Estimate: to Saving:) | internal | caught | line 23: [K:roi.ROI-03] is Estimated; say so in the sentence ("estimate") |
| Call the status Green in the headline | internal | caught | "Headline" does not say the computed status, Amber |
| Add "on track" to the headline | client | caught | "Headline" says "on track" but the computed status is Amber |
| Remove the citations from a sentence with numbers | internal | caught | line 21: "Measured: pilot yard dwell time is down 18.0%, ..." states 18.0, 20, 78.7, 96.0 but cites nothing |
| Cite a source that does not hold the number | internal | caught | line 11: 17 is not in K:vendor.cutoff_date, S:standups/2026-12-02.md#p3, K:vendor.effort_days, R:sprints/sprint-11.md#s3; use the number exactly as a cited source gives it, or cite the source that has it |
| Use engineering jargon (sprint velocity) | internal | caught | line 15: "Sprint" is engineering jargon; say what it means for the business |
| Put a ticket number in the text | internal | caught | line 11: a ticket number in the text; say what the work is (the citation can carry the ticket) |
| Add an em dash | internal | caught | line 15: em or en dash; use a comma, colon or full stop |
| Write money with "$" and K | internal | caught | line 27: write money as USD 1,234, not with $ |
| Write a number in words (three weeks late) | client | caught | line 9: "three" is a number in words; write it in digits and cite where it comes from |
| Drop a decision the audience owns (d3) | internal | caught | decision d3 is missing: Last day to commit the 6 days of interface work so it finishes before UAT on 4 January 2027 |
| Give a decision only one option | internal | caught | line 29: a decision gives at least two options, written A) and B) |
| Name the wrong person under Who decides | internal | caught | line 27: decision d1 must be made by Grace Holloway; name them under Who decides |
| Drop the cost of waiting | internal | caught | line 29: a decision says the cost of waiting and cites the fact behind it |
| Invent a quote | internal | caught | line 33: quote "the data ships on Monday" is not word for word in M:mail/2026-11-23-carrier-master-data.md#m6 |
| Add a fourth risk | internal | caught | "Risks that need you" has 4 risks; keep the 3 that need leadership, move the rest to "Also watching" |
| Raise a risk without the update it was buried in | internal | caught | line 11: a risk needs the update it was buried in (a standup, report, mail, minutes, ticket or SOW citation) |
| Put Orbitline's team cost on the client page | client | caught | line 24: "margin" is an internal cost word; leave it out of the client page |
| Go over the word limit | internal | caught | 589 words; keep the page to 450 words or less (title, headings and citations not counted) |
