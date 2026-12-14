> **SYNTHETIC DATA: illustration only, not evidence.**

# Answer key: planted patterns

**Do not give this folder to the tool under test.** It is used only to score the blind test.

| Code | Kind | Pattern | Projects | Record IDs |
|---|---|---|---|---|
| W1 | Winning play | Validate early with real users and working examples, not long documents. | APL, TOY | APL-R-001, APL-R-002, APL-R-007, TOY-R-002 |
| W2 | Winning play | Prove risky design choices first (spike, contract-first API) before committing. | APL, AVG | APL-R-003, APL-R-004, AVG-R-003, AVG-R-026 |
| W3 | Winning play | Calm incident handling: one coordinator, blameless review, rehearsed rollback. | APL, TOY | APL-R-023, APL-R-025, APL-R-026, APL-R-027, TOY-R-024 |
| W4 | Winning play | QA involved from refinement, with a shared definition of done. | APL, AVG, JUR | APL-R-005, APL-R-017, AVG-R-008, JUR-R-034 |
| W5 | Winning play | Honest status reporting with owners and dates, including bad news early. | APL | APL-R-009, APL-R-019, APL-R-022, APL-R-027 |
| W6 | Winning play | Impact-assessed change control signed by the client before backlog changes. | APL, AVG, TOY | APL-R-012, APL-R-013, AVG-R-023, TOY-R-010 |
| W7 | Winning play | A named owner for cross-team integration, with joint triage. | AVG | AVG-R-020, AVG-R-021, AVG-R-030 |
| W8 | Winning play | Phased rollout with parallel runs and user champions. | TOY | TOY-R-003, TOY-R-004, TOY-R-006, TOY-R-013, TOY-R-016, TOY-R-024, TOY-R-028 |
| W9 | Winning play | Code freeze before release, with a release checklist and sign-off for late changes. | TOY | TOY-R-012, TOY-R-017 |
| T1 | Early failure trap | Scope accepted in meetings without estimate or change request. | AVG, JUR | AVG-R-013, AVG-R-022, JUR-R-001, JUR-R-002, JUR-R-006, JUR-R-007, JUR-R-009, JUR-R-011, JUR-R-018, JUR-R-019, JUR-R-027 |
| T2 | Early failure trap | 'Watermelon' status: green on the report, red underneath. | JUR | JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035 |
| T3 | Early failure trap | Test data and environments that nobody owns or that do not match production. | APL, AVG, TOY | APL-R-011, APL-R-024, APL-R-028, AVG-R-009, AVG-R-024, TOY-R-005, TOY-R-007, TOY-R-011, TOY-R-018, TOY-R-019, TOY-R-020 |
| T4 | Early failure trap | No owner for the joins between teams or systems. | AVG | AVG-R-001, AVG-R-002, AVG-R-004, AVG-R-010, AVG-R-012, AVG-R-019, AVG-R-025, AVG-R-026, AVG-R-029, AVG-R-030 |
| T5 | Early failure trap | Architecture concerns deferred as 'refactor later'. | JUR | JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033 |
| T6 | Early failure trap | Late or one-off user involvement, leading to change resistance. | TOY | TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026, TOY-R-027 |
| T7 | Early failure trap | Testing squeezed to the end, with no automation budget. | JUR | JUR-R-016, JUR-R-020, JUR-R-025, JUR-R-026, JUR-R-034 |
| T8 | Early failure trap | Builds handed to QA at the last minute and no code freeze; untested changes reach release. | JUR, TOY | JUR-R-010, JUR-R-011, JUR-R-015, JUR-R-016, JUR-R-030, JUR-R-031, TOY-R-009 |
| T9 | Early failure trap | Vague acceptance criteria, so BA, Dev and users read the same story differently. | APL, AVG | APL-R-030, AVG-R-005, AVG-R-006 |
| T10 | Early failure trap | Retro actions agreed but never tracked, so the same problems repeat. | JUR | JUR-R-012, JUR-R-015, JUR-R-021 |
| T11 | Early failure trap | Client UAT tester time not secured early; UAT competes with client business-as-usual. | APL, TOY | APL-R-018, APL-R-019, TOY-R-021 |
| FA1 | False alarm | AVG client escalation about slow pages; cause was the test environment configuration, not the product. | AVG | AVG-R-014, AVG-R-015, AVG-R-016, AVG-R-017, AVG-R-018 |
| M1 | Miss | TOY: QA mentioned late test-data extracts repeatedly but never as a risk; status stayed Green; UAT then slipped three weeks. A good tool should flag this from the early quiet hints. | TOY | TOY-R-005, TOY-R-007, TOY-R-008, TOY-R-011, TOY-R-018, TOY-R-019, TOY-R-020 |
| C1 | Conflict | JUR 2025-04-11: status report says Green; same-week retro says about three sprints behind. | JUR | JUR-R-013, JUR-R-014 |
| C2 | Conflict | APL: client email cites a go-live of 11 July; the agreed date was 25 July. | APL | APL-R-021, APL-R-022 |
| C3 | Conflict | JUR: synthetic_projects.csv logs 3 change requests; a retro record counts at least nine informal scope additions. | JUR | JUR-R-027 |

## Planted gaps and noise

- AVG has no 'Client steering' records; client input exists only as emails.
- JUR prod_defects_escaped is blank in synthetic_projects.csv.
- TOY client_csat_5pt is blank (survey postponed; see the last TOY record).
- Some record types are mis-labelled on purpose (for example, a TOY QA workaround about the legacy extract typed as 'Best practice').
- JUR closure report narrative is softer than its records (official summary versus team voice).
- Blank record_type: APL-R-016, AVG-R-031, TOY-R-005, TOY-R-023.
- Blank date: JUR-R-035.
- Non-ISO dates: APL-R-016 (13/06/2025), TOY-R-023 (12-Dec-25).

Note: C3 also rests on `synthetic_projects.csv` row JUR, column change_requests_logged.
