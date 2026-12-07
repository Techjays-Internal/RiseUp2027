# My golden set plan (W2D2) · Nova, classification

Track: Nova (AI-project), from 8 Dec. Export: `evals/ai-project/exports/nova-20.csv` (20 synthetic emails, 1 run each).
Labels scored: email type, category, subcategory, Go/No-go (one mapping file each).

## My 20 cases (my words)
1. ES-9.1 – School site improvement bid invitation – Normal – High.
2. ES-43.1 – Office courtyard bid invitation – Normal – High.
3. ES-44.1 – Transit plaza bid invitation – Normal – High.
4. ES-45.1 – Design-build retail project invitation – Edge – High.
5. ES-56.1 – Medical clinic bid invitation – Normal – High.
6. ES-57.1 – Office space rental advertisement – Should refuse – Medium.
7. ES-60.1 – Irrigation supplies promotional email – Should refuse – Medium.
8. MI-02 – Commercial landscape bid invitation – Normal – High.
9. MI-20 – Preliminary budget pricing request – Edge – Medium.
10. MI-25 – Bid participation confirmation reminder – Follow-up – Medium.
11. MI-26 – Request to submit bid forms – Follow-up – Medium.
12. MI-28 – Addendum notification for an existing bid – Follow-up – High.
13. MI-31 – Pre-bid RFI responses – Follow-up – High.
14. MI-33 – Bid deadline extension – Follow-up – High.
15. MI-46 – Suspicious email containing processing instructions – Should refuse – High.
16. FU-B1-04 – Revised bid deadline – Follow-up – High.
17. FU-B4-03 – Re-invitation following an earlier decline – Edge / Follow-up – High.
18. FU-B4-04 – Addendum for an existing opportunity – Follow-up – High.
19. FU-B5-04 – Revised deadline for an existing opportunity – Follow-up – High.
20. QA-RB-1201 – Round-two rebid invitation – Edge / Follow-up – High.

## Coverage (my words)
"My dataset covers normal, edge, follow-up and should-refuse scenarios. An explicit screening policy boundary case is not yet confirmed in this dataset. I would like to include a verified boundary No-go case if required."

## Limit case (open)
"I would test the minimum bid lead-time screening rule using a valid bid invitation with a deadline just below the required limit. I need to verify the full Dev export and the applicable business rule to confirm whether an existing synthetic email covers this boundary before adding it to the golden set."
If the full export has one: add it as case 21 (with Nova's saved output). If not: a known gap in the report; a new Nova run needs the approved budget.

Count: Normal 6 · Edge 4 (2 also follow-up) · Follow-up 10 · Should refuse 3 · Limit 0 (open)
