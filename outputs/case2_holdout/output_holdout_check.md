> SYNTHETIC DATA: illustration only, not evidence.

# Holdout check: TOY records against the patterns in output.md

Data used: holdout_TOY/records_TOY.csv (30 records, TOY-R-001 to TOY-R-030). Run date: 2026-12-17.
The patterns and labels in output.md are not changed. This check only says whether the TOY records confirm, contradict or do not mention each one.
Status: DRAFT for PM review.

Rules used:
- **Confirms:** a TOY record shows the same habit or the same warning sign.
- **Contradicts:** a TOY record shows the habit failing, or the warning sign without the harm.
- **Not mentioned:** no TOY record speaks to it directly. A related record is noted where one exists.

## 1. Patterns from output.md

| Pattern (label in output.md) | TOY result | TOY record IDs | In their words |
|---|---|---|---|
| Pin down requirements with real cases and worked examples (Strong) | Confirms (play side) | TOY-R-002 | "found 11 workarounds that aren't written down anywhere" (TOY-R-002) |
| Every scope change gets an impact note and a sign-off (Strong) | Confirms (play side) | TOY-R-010 | "client signed off with the impact noted" (TOY-R-010) |
| Status that reflects finished, checked work (Strong) | Confirms (trap side) | TOY-R-008, TOY-R-019, TOY-R-020 | "Green. Sprint goals met. No new risks." (TOY-R-008); "This was not on the risk log." (TOY-R-019) |
| Release-day controls: checklist and freeze (Strong) | Confirms (both sides) | TOY-R-009, TOY-R-012, TOY-R-017, TOY-R-024 | "a merge went in after we'd signed off the build" (TOY-R-009); "code freeze made a real difference this time. we actually tested what shipped for once" (TOY-R-017) |
| Test against production-like environments and data (Emerging) | Confirms (trap side) | TOY-R-018, TOY-R-019 | "masked prod extract isn't ready" (TOY-R-018); "UAT start delayed 3 wks waiting on test data." (TOY-R-019) |
| Show the client working software early (Emerging; common practice, not a differentiator) | Confirms (play side) | TOY-R-004, TOY-R-006, TOY-R-013 | "flags confusing screens within hours" (TOY-R-006); "Pilot region feedback's better than we expected tbh." (TOY-R-013) |
| Prove the risky technical foundation during Design (Emerging) | Not mentioned | Related: TOY-R-003, TOY-R-014 | No spike is recorded. TOY-R-003 plans a staged rollout with a way back, and TOY-R-014 shows the legacy data took "2x the estimate" (TOY-R-014). PM to judge. |
| One named owner for each integration and outside dependency (Emerging) | Confirms (trap side) | TOY-R-005, TOY-R-007, TOY-R-011, TOY-R-018, TOY-R-020 | "most of tues waiting on the extract from the old system again" (TOY-R-005); "we mentioned the extract delays every single sprint. just never called it a risk" (TOY-R-020) |
| Give testers the work early, with time to test (Emerging) | Not mentioned | Related: TOY-R-007 | Testing started late, but the cause was late data, not late builds: "data dump came weds not mon" (TOY-R-007). |
| Regression testing done mostly by hand (Emerging) | Not mentioned | none | none |
| Run incidents with one lead and a blameless write-up (Single-project lesson) | Not mentioned | none | No release incident is recorded. |
| Agree a severity rule for anything that touches money (Single-project lesson) | Not mentioned | none | none |
| Spread code review across the team (Single-project lesson) | Not mentioned | none | none |
| Plan for reduced client tester time in UAT (Single-project lesson) | Confirms (the risk recurs; no plan is recorded) | TOY-R-021 | "our UAT testers are stretched with year-end so we've only got half days from them until mid-Dec" (TOY-R-021) |
| Tell the client which environment they are looking at (Single-project lesson) | Not mentioned | none | none |
| Contract-first integration specs (Single-project lesson) | Not mentioned | Related: TOY-R-011 | An interface changed without notice, but no spec is discussed: "3rd time the legacy extract columns changed" (TOY-R-011). |
| Pair front-end and back-end work (Single-project lesson) | Not mentioned | none | none |
| Document shared test tools for new joiners (Single-project lesson) | Not mentioned | none | none |
| Follow through on retro actions (Single-project lesson) | Confirms (trap side) | TOY-R-020 | "we kept soaking it up" (TOY-R-020) |
| Sustained weekend work before release (Single-project lesson) | Not mentioned | none | none |
| Stay reachable for the client when things go wrong (Single-project lesson) | Not mentioned | Related: TOY-R-016 | The team went to listen to a worried region, but this was about change, not a failure. |

Totals: Confirms 9, Contradicts 0, Not mentioned 12 (21 patterns).

Notes for the PM:
- No TOY record contradicts a pattern. This does not prove the patterns: TOY has no projects.csv row, so its slip, budget and defect figures are unknown, and "no score available" (TOY-R-030) means CSAT is unknown too.
- If TOY were added to the library, two Single-project lessons would become Emerging: "Plan for reduced client tester time in UAT" and "Follow through on retro actions". The Emerging pattern "One named owner for each integration and outside dependency" would become Strong. Labels in output.md are not changed here.
- "Show the client working software early" is confirmed, but it stays flagged as common practice, not a differentiator.

## 2. TOY themes no pattern covers

| Theme | Type | TOY record IDs | In their words |
|---|---|---|---|
| Users who resist leaving the old system | Trap | TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026 | "They won't give those up without a fight." (TOY-R-001); "half the worry was about training time, not the system" (TOY-R-016); "a few people are still keeping their own spreadsheets 'just in case'" (TOY-R-026) |
| A network of user champions in each region | Play | TOY-R-004, TOY-R-028 | "champions kept hypercare quiet. most questions got answered in the region before they ever got to us" (TOY-R-028) |
| Training only before go-live, not after | Trap | TOY-R-027 | "people needed a refresher after go-live, not just before" (TOY-R-027) |
| Staged migration with a parallel run | Play | TOY-R-003, TOY-R-025 | "Migrate region by region with a 2-week parallel run each time." (TOY-R-003); "Old system read-only until March for reference." (TOY-R-025) |
| Poor quality of legacy data | Trap | TOY-R-014, TOY-R-023, TOY-R-029 | "old system stored dates in 3 different formats" (TOY-R-014); "same customer typed differently in different regions" (TOY-R-023); "4 in prod, all edge cases in historical data pre-2012" (TOY-R-029) |

Uncovered themes: 5.

## 3. Input notes (TOY, checked by reading the file)
- TOY-R-005: record_type blank. Tagged by text.
- TOY-R-023: record_type blank. Tagged by text.
- TOY-R-023: date "12-Dec-25" is not YYYY-MM-DD. Reported as found, not corrected.
- TOY-R-030: no satisfaction score. Unknown.
- check_inputs.py was not run on records_TOY.csv, because the prompt gave no projects.csv row for TOY. These checks were done by reading the file.
- Privacy: some TOY records hint at single people. They are not quoted in those parts, and no person is named.
