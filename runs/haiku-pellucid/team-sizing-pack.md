# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 19:29 · model `haiku`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **39.5 person-weeks** (the SOW gives no estimate).
- Peak: **7.25 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | senior | · | 1.5 | · | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.25 | 3.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **2** | **7.25** | **3.25** | **39.5** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Main language or framework:** Which main language or framework will the assistant and admin view be built with? Section 5.1 says this is decided in Discovery. (blocks: Frontend engineer, Backend engineer, ML engineer, Tech lead)
- **Hosting platform:** Which hosting platform will the assistant run on? Section 5.1 says this is decided in Discovery. (blocks: DevOps engineer, Backend engineer, ML engineer)
- **Language model provider:** Which language model provider will the assistant use? Section 5.1 says this is decided in Discovery. (blocks: ML engineer)
- **Employee channel:** Which channel will employees use to reach the assistant? Section 2.4 says the Client chooses it during discovery. (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Employee Q&A assistant with policy citations** (ML engineer, L, P2) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to HR agent** (Backend engineer, M, P2) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel availability** (Integration engineer, M, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Orbitline project management** (Delivery manager, M, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Tracking M1 and the open Discovery choices** [MUST] · clause 4.1

Question: M1 requires the employee channel, hosting platform, language model provider and main language or framework to be agreed in Discovery, and all four are still open (Q1 to Q4). How would you track M1 through the two Discovery weeks, and what would you do if one of those choices is still open when Build is due to start?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names M1 but gives no tracking method or decision rule for an open choice. | Names M1 and a tracking method against the P1 end date but does not say what happens to P2 if a choice is open. | Names the four open choices (Q1 language or framework, Q2 hosting, Q3 model provider, Q4 employee channel), a tracking method against the P1 end date, and a rule that P2 does not start on an open choice without a recorded decision. | Meets three and also names the escalation path to the Orbitline project manager and the Client, and a dated decision record that closes each of Q1 to Q4. |

**Checking the Orbitline team against the sized plan** [nice] · clause 4.1

Question: Orbitline provides a project manager and an engineering team sized at Discovery, with 2.0 FTE in P1, 7.25 FTE in P2 and 3.25 FTE in P3. What would you check before P2 starts to confirm the named team still matches those figures?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will be checked without naming what is compared. | Names the team size but not the phase FTE figures to compare against. | Names the P2 (7.25 FTE) and P3 (3.25 FTE) figures, compares named staff against each role's loads, and states who signs off the match. | Meets three and also names how a shortfall in any role would be raised with the Client and the change to the M2 milestone plan that would follow. |

**Agreeing M3 pilot sign-off criteria with the HR team** [MUST] · clause 4.1

Question: M3 is the pilot with the HR team signed off in P3. What would you agree with HR before P3 starts so that sign-off is a decision against stated criteria for the assistant, not an open discussion?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says HR will sign off the pilot without naming any criteria or a sign-off date. | Names the HR sign-off and a date but no criteria for it. | Names the pilot sign-off criteria for the assistant, the HR person who signs, and the date in P3 on which sign-off is due. | Meets three and also names how a failed criterion is handled and how the pilot results are recorded for the M3 record. |

Red flags: Starts P2 Build with any of Q1 to Q4 still undecided and no named owner for each open choice.; Treats M3 as the HR team's responsibility with no sign-off criteria agreed in advance.; Cannot say which phase FTE figure the Orbitline team is checked against.; Plan status is needs_input: does not accept any technology as settled until the Discovery decision is recorded.

### Tech lead

**Choosing the main language or framework in Discovery** [MUST] · clause 2.1

Question: Q1 asks which main language or framework the assistant and the HR admin view will be built with, to be decided in Discovery under section 5.1. What evidence would you require before recommending one, and how would you record the decision so M1 can be signed off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Recommends a choice without naming any evidence or record. | Names evidence to gather but does not say how the decision is recorded for M1. | Names the evidence needed for W1 (fit with the 140 HR policy documents and the citation requirement) and for W3 (what the HR admin view must show), and records the decision as an M1 item with an owner. | Meets three and also names the trade-offs between the citation requirement and the hand-off path in W2, and the criteria for reopening the decision if Build finds a blocker. |

**Choosing the hosting platform and model provider against the citation requirement** [MUST] · clause 2.1

Question: Q2 and Q3 ask which hosting platform and which language model provider the assistant will use. How would you compare the options against the requirement that every answer carries a citation to the policy it came from?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a hosting or model choice with no comparison. | Compares options on general criteria but not against the citation requirement. | Compares each option against the citation requirement for the 140 HR policy documents and against the hand-off needs of W2, and records the result for M1. | Meets three and also names the test the chosen option must pass in staging before M2 and the fallback option if it fails. |

**Designing the boundary between answers and hand-off** [nice] · clause 2.2

Question: When the assistant is not confident, or the employee asks for a person, the employee must reach an HR agent. How would you design the boundary between the answer path in W1 and the hand-off in W2 so that no question is dropped?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says hand-off will happen without describing the boundary. | Names the two triggers but not what happens to a question at the boundary. | Names both triggers, the single point where the answer path passes a question to the hand-off, and the record kept for every question that reaches it. | Meets three and also names how the boundary is tested in staging and how a dropped question would be detected. |

**Quality gate for M2 assistant answering in staging** [nice] · clause 2.4

Question: M2 is the assistant answering in staging. Which check for each of W1 to W4 would you require before M2 is signed off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a general test without naming a workstream. | Names checks for some workstreams but not all four. | Names one check per workstream: citations on answers (W1), hand-off on low confidence and on a request for a person (W2), unanswered question list and policy upload (W3), and availability on the chosen channel (W4). | Meets three and also names the pass threshold for each check and who signs off each one. |

Red flags: Names a language, framework, hosting platform or model provider before Q1 to Q3 are decided in Discovery.; Chooses the employee channel before the Client has answered Q4.; Cannot describe how a question moves from the answer path to the HR hand-off.; Plan status is needs_input: keeps judgements to the open questions Q1 to Q4 and does not treat any unnamed technology as a fact.

### Backend engineer

**Hand-off triggers for low confidence and requests for a person** [MUST] · clause 2.2

Question: Describe how the assistant decides it is not confident enough to hand off, and how an employee's request for a person triggers the same hand-off to an HR agent in this project.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the assistant hands off when needed without naming a trigger. | Names one trigger (low confidence or request for a person) but not both. | Names both triggers, states how the confidence signal is read, and states that a request for a person always goes to an HR agent. | Meets three and also names a test for each trigger and the behaviour when the confidence signal is missing. |

**Passing context to the HR agent on hand-off** [MUST] · clause 2.2

Question: When a hand-off to an HR agent happens, what must the agent receive so the employee does not have to repeat the question?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the agent receives the case without naming any content. | Names the question but not the policy citation or the reason for hand-off. | Names the employee's question, any policy citation the assistant found, and the reason for hand-off, and states the agent receives all three together. | Meets three and also names how the context is checked in staging and what happens when a citation is missing. |

**Recording hand-offs for the HR admin view** [nice] · clause 2.2

Question: Every hand-off that is not answered must appear in the HR admin view built under W3. Which fields would you store for each hand-off so the admin view can list it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says unanswered questions are stored without naming fields. | Names the question but not the time asked or the reason for hand-off. | Names the question text, the time asked, the reason for hand-off and an identifier, and states these match the fields the admin view reads. | Meets three and also names how records are kept if the admin view is unavailable. |

**Hand-off readiness in staging for M2** [nice] · clause 2.2

Question: What evidence would show the hand-off works in staging before M2 is signed off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the hand-off will be tested without naming a test or result. | Names a test but not the result it must show. | Names test cases for both triggers and states the result required, which is that no question is dropped in staging. | Meets three and also names how a dropped question would be logged and fixed before M3. |

Red flags: Designs the hand-off so a low-confidence answer is returned to the employee with no route to an HR agent.; Passes the employee to an HR agent with no question or citation context.; Cannot name the fields the HR admin view needs from each hand-off.; Plan status is needs_input: does not name a platform, language or tool for the hand-off, since Q1 and Q2 are still open.

### Frontend engineer

**HR view of unanswered questions** [MUST] · clause 2.3

Question: HR must see unanswered questions in the admin view built in P2 so they can decide whether to upload a new policy version. Which fields would you show for each unanswered question so HR can make that decision?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the list is shown without naming any field. | Names the question text but not the time asked or the hand-off reason. | Names the question text, the time asked and the hand-off reason, and states how HR can act on each item. | Meets three and also names how items are grouped or filtered so HR can find repeated gaps across the 140 HR policy documents. |

**Policy version upload and version shown on answers** [MUST] · clause 2.3

Question: HR uploads new versions of the 140 HR policy documents. After an upload, how would the admin view show which policy version each assistant answer cites?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a document can be uploaded without any version handling. | Names an upload but not how the version is shown against answers. | Names the upload step, a version label on each policy, and how the active version is shown against the answers that cite it. | Meets three and also names how a superseded version is kept for earlier answers and how HR confirms the upload took effect. |

**Usability checks with HR reviewers before M2** [nice] · clause 2.3

Question: How would you test the HR admin view with HR reviewers before M2 is signed off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the view will be tested without naming reviewers or tasks. | Names HR reviewers but not the tasks they must complete. | Names HR reviewers and two or more tasks, such as reviewing an unanswered question and uploading a policy version, with the result needed for M2. | Meets three and also names how reviewer findings are logged and resolved before M3. |

Red flags: Builds the unanswered question list with no time or reason, so HR cannot judge the gap.; Uploads a new policy version with no record of which version the answers cite.; Names a front-end framework or tool before Q1 is decided in Discovery.; Plan status is needs_input: does not treat any technology as settled until Q1 is recorded.

### Integration engineer

**Connecting the assistant to the chosen employee channel** [MUST] · clause 2.4

Question: Q4 asks which channel employees will use, and the Client chooses it during Discovery. What would you need to know about that channel before you start the integration in P2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts the integration without naming what must be known about the channel. | Names the channel but not its access or message requirements. | Names how employees sign in or reach the channel and the message format the assistant must send and receive, and records the Client's written channel choice before integration starts. | Meets three and also names how the channel's limits on message size or response time are tested against the hand-off path in W2. |

**Keeping the assistant available to employees during the pilot** [MUST] · clause 2.4

Question: W4 requires the assistant to be available to employees on the chosen channel during the P3 pilot with the HR team. How would you confirm and monitor availability for the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says availability will be watched without naming how. | Names a check but not how outages are detected. | Names a readiness check before P3, a monitor for outages during the pilot, and the owner who acts on an outage. | Meets three and also names the recovery steps and how each outage is logged for the M3 review. |

**Pilot readiness check on the channel before P3** [nice] · clause 2.4

Question: What would you check on the employee channel before the HR pilot starts in P3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the channel will be checked without naming any check. | Names a check but not the pass result. | Names an end-to-end test from the channel to the assistant and back, the HR users who run it, and the pass result required. | Meets three and also names a rollback step if the test fails and who decides whether to proceed. |

Red flags: Starts the channel integration before the Client has recorded the employee channel choice for Q4.; Cannot name any monitoring step for availability during the pilot.; Assumes a channel's access rules without checking them with the Client.; Plan status is needs_input: Q4 is open. Keeps channel discussion to what is known and does not name a channel that is not yet chosen.

### ML engineer

**Citation for every answer from the 140 HR policy documents** [MUST] · clause 2.1

Question: Every answer must cite the policy it came from, drawn from the Client's 140 HR policy documents. How would you check in staging that each answer carries a valid citation, and what happens to an answer that cannot be cited?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says answers will cite policies without naming a check. | Names a citation check but not what happens to an uncited answer. | Names the check that each citation points to one of the 140 HR policy documents, and states that an uncited answer is not returned to the employee and goes to the hand-off path. | Meets three and also names the sample size, the failure rate that blocks M2, and how a citation error is traced to its source document. |

**Confidence threshold and hand-off to W2** [MUST] · clause 2.1

Question: When the assistant is not confident, it must hand off to an HR agent through the W2 path. Where would you set the confidence threshold, and how would you show that the hand-off fires at the right point?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the assistant hands off when unsure without naming a threshold. | Names a threshold but not how the hand-off is shown to fire at it. | Names where the threshold is set, how a below-threshold answer is routed to W2, and a test that shows answers just above and just below the threshold behave differently. | Meets three and also names how the threshold is reviewed against the HR team's feedback and how it is changed after M2 without breaking the citation check. |

**Answer quality evaluation before M2** [nice] · clause 2.1

Question: Before M2 is signed off, what evidence would show the assistant answers HR policy questions correctly enough to move to pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says answers will be reviewed without naming a method or result. | Names a review method but not the result it must reach. | Names a set of HR policy questions with known answers from the 140 documents, the share of correct and cited answers required, and who reviews the results. | Meets three and also names how wrong answers are traced to the policy text and fixed before M3. |

Red flags: Returns an answer with no policy citation to the employee.; Sets a confidence threshold with no test showing when the hand-off fires.; Names a language model provider or tool before Q3 is decided in Discovery.; Plan status is needs_input: Q1 and Q3 are open. Does not treat any model or framework as chosen until the decision is recorded.

### QA engineer

**Testing citations on every assistant answer** [MUST] · clause 2.1

Question: Each assistant answer must cite a policy from the 140 HR policy documents. How would you test that every answer in staging carries a valid citation, and how would you record an answer that fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says answers will be tested without naming the citation check. | Names a citation test but not how failing answers are recorded. | Names the check that each citation points to one of the 140 documents, the test sample, and a failure log that records each uncited answer. | Meets three and also names the failure rate that blocks M2 and how each failure is traced to a source document for the ml engineer. |

**Testing the hand-off on both triggers** [MUST] · clause 2.2

Question: The hand-off to an HR agent must fire on low confidence and on a request for a person. What test cases would you write to show that neither trigger drops a question?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the hand-off will be tested without naming cases. | Names a test case for one trigger but not both. | Names a test case for each trigger, the expected hand-off result for each, and the rule that no question is left without a route to an HR agent. | Meets three and also names edge cases such as a missing confidence signal and how each result is logged for M2. |

**Testing the HR admin view and policy upload** [nice] · clause 2.3

Question: How would you test that HR can see unanswered questions and upload a new policy version in the admin view?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the admin view will be tested without naming a task. | Names one task but not the expected result. | Names the unanswered question list and the policy upload as test tasks, with the expected result for each, including the version shown against answers. | Meets three and also names how a failed upload is re-run and how the result is recorded for M2. |

**Testing channel availability and pilot readiness** [nice] · clause 2.4

Question: How would you test that the assistant is available to employees on the chosen channel before and during the P3 pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says availability will be tested without naming a test. | Names an availability test but not the result it must show. | Names an end-to-end test from the channel to the assistant and back before P3, the pass result required, and the availability check run during the pilot. | Meets three and also names the outage log format and how outages are reported to the M3 review. |

Red flags: Signs off M2 with no test of the citation on each answer.; Tests the hand-off on one trigger only.; Cannot name the result each test must show before M2 or M3.; Plan status is needs_input: test cases are written against the described behaviour, not against a platform or tool that is not yet chosen.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Open choices Q1 to Q4 listed with an owner and a decision status each. | Discovery decision log lists Q1 to Q4, each with an owner and status field. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Orbitline team roster matched to the phase loads for P1 to P3. | Roster sheet lists each named person against their role loads and the 2.0, 7.25 and 3.25 FTE totals. | W5 |
| End of week 2 | Fri 12 Mar 2027 | M1 decision record signed by the Client and the Orbitline project manager. | Signed M1 record showing the channel, hosting platform, model provider and language or framework decisions. | P1 |
| Day 30 | Tue 30 Mar 2027 | Build tracked against M2 with a regular review of open items. | Build status report listing open items and the current M2 readiness status. | P2 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Open questions Q1 to Q3 restated in writing with the evidence each one needs. | Written note listing Q1, Q2 and Q3, each with its evidence requirement. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Options for the language or framework, hosting platform and model provider compared against the citation requirement. | Comparison table showing a pass or fail against the citation requirement for each option. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Decisions for Q1 to Q3 recorded for M1 with the reasons for each. | M1 decision record with reasons and a named owner for each choice. | P1 |
| Day 30 | Tue 30 Mar 2027 | M2 quality gate agreed with the lead of each workstream in Build. | Signed M2 gate checklist covering the checks for W1 to W4. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | The two hand-off triggers, low confidence and a request for a person, understood. | Written summary naming both triggers and the rule that a request for a person always goes to an HR agent. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Boundary between the answer path and the hand-off agreed with the ml engineer. | Agreed boundary note showing the single point where a question passes to the hand-off. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Hand-off record fields agreed with the frontend engineer for the HR admin view. | Field list for each hand-off matched to the fields the admin view reads. | W2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off tested in staging on both triggers. | Staging test log showing both triggers hand off and no question dropped. | P2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | The two HR admin needs, unanswered questions and policy uploads, understood. | Written list of the two admin needs with the HR contact who confirmed them. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Admin view fields confirmed: question text, time asked and hand-off reason. | Field specification signed off by the HR contact. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Policy upload and version display working in staging. | Upload test showing a version label shown against each cited answer. | P2 |
| Day 30 | Tue 13 Apr 2027 | HR reviewers complete the two admin tasks during the pilot. | Reviewer task log recording the unanswered question review and the policy upload. | P3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Employee channel choice for Q4 confirmed in writing by the Client. | Client's written channel choice filed before integration work starts. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Channel access and message format documented. | Channel requirements note covering sign-in, message format and size or time limits. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Assistant connected to the channel in staging. | Staging test showing a message sent on the channel and answered by the assistant. | P2 |
| Day 30 | Tue 13 Apr 2027 | Availability monitor and outage owner in place for the pilot. | Monitor configured and outage owner named in the pilot runbook. | P3 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | The citation rule and the scope of the 140 HR policy documents understood. | Written summary of the citation rule and the confirmed document set. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Citation check defined so each answer points to one of the 140 documents. | Check specification with a pass rule and a rule for uncited answers. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Confidence threshold set and tested against the hand-off trigger. | Threshold record and test results showing the hand-off fires at the threshold. | W1 |
| Day 30 | Tue 13 Apr 2027 | Answers in staging meet the citation check before M2. | Staging check report with the citation pass rate for the sample tested. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Test scope confirmed for W1 to W4 against the M2 milestone. | Test scope note listing one check per workstream and its M2 result. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Citation and hand-off test cases written. | Test case list with the expected result for each case. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Admin view and channel test cases ready for staging. | Test case list covering the HR admin view and the channel, with the pass result required for each. | P2 |
| Day 30 | Tue 13 Apr 2027 | Pilot test run completed with the HR team. | Pilot test report with results set against the M3 sign-off criteria. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 5.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
