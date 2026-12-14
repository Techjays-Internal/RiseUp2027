# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:44 · model `haiku`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **34 person-weeks** (the SOW gives no estimate).
- Peak: **6 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 0.5 | 0.5 | 0.5 | 4 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | senior | · | 1.5 | 1.5 | 9 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.25 | 3.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **1.5** | **6** | **3.5** | **34** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Hosting platform:** Which hosting platform will the assistant run on? The SOW says hosting will be decided in Discovery. (blocks: DevOps engineer, Backend engineer, ML engineer)
- **Language model provider:** Which language model provider will be used? The SOW says the model provider will be decided in Discovery. (blocks: ML engineer)
- **Main language or framework:** What is the main language or framework for the assistant, admin view and hand-off? The SOW says the technology stack will be decided in Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Integration engineer)
- **Employee channel:** Which channel will employees use to reach the assistant? The SOW says the Client chooses it during discovery. (blocks: Integration engineer)

## Workstreams found in the SOW

- **W1 Policy-grounded employee assistant with citations** (ML engineer, L, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to HR agent when not confident or on request** (Backend engineer, M, P2) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 Admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Make the assistant available on the Client's chosen channel** (Integration engineer, S, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Orbitline project management** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone tracking to M1, M2 and M3** [MUST] · clause 4.1

Question: Discovery must end at M1 with the channel, hosting and model choice agreed, and the pilot must end at M3 with HR sign-off. How would you track those three milestones, and what would you escalate to the Client if M1 is not agreed by the end of P1?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no milestone, or lists M1 to M3 without an owner or a status measure. | Names M1, M2 and M3 and a status report, but does not say what triggers an escalation. | Names M1, M2 and M3, names an owner for each open decision (Q1 to Q4), and states an escalation trigger such as M1 not agreed by the end of P1. | Meets the three-milestone tracking and also shows how an M1 slip moves the P2 start and the staffing plan, with a proposed fallback. |

**Shared delivery with the Orbitline project manager** [MUST] · clause 4.1

Question: Orbitline provides a project manager and an engineering team sized at discovery. How would you split responsibilities with that project manager across P1, P2 and P3 for the assistant, the hand-off and the admin view?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate responsibilities, or assumes Orbitline's project manager covers everything. | States a split of responsibilities but does not name the decisions each side owns. | Names which decisions and reports sit with the delivery manager and which sit with the Orbitline project manager, for each phase. | Meets the split and also describes a written decision log and a joint review point before each milestone. |

**Load tracking against the sized plan** [nice] · clause 4.1

Question: The plan is 34 person-weeks, with a peak of 6.0 FTE in Build and a 0.5 FTE delivery manager load in every phase. How would you check actual team load against this plan each phase, and what would you raise if a role's load changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention checking load, or does not connect load to the plan. | Says load will be checked but gives no comparison measure. | Compares actual FTE by role and phase to the plan each phase and names the change that triggers a raise to the Client. | Meets the comparison and also shows the effect of a load change on the M2 and M3 dates. |

Red flags: Cannot name M1, M2 and M3 or say what each one unlocks.; Plans to start Build before M1 is agreed and does not name the risk.; Treats the hosting platform, model provider, main language or employee channel as already decided when the SOW leaves them to Discovery.

### Tech lead

**Component boundaries for the assistant, hand-off and admin view** [MUST] · clause 2.1

Question: The assistant must answer from the Client's 140 HR policy documents with a citation for every answer, hand off to an HR agent when not confident, and offer an admin view for unanswered questions and policy uploads. Which component boundaries would you set before Build starts at M1?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no boundary, or describes one component for all three workstreams. | Names the three workstreams as separate components without naming what passes between them. | Names separate components for answering, hand-off and admin, and states the data passed between them, including the citation and the confidence signal. | Meets the boundaries and also names the interface contracts and how each one is tested before M2. |

**Settling open technical choices in Discovery** [MUST] · clause 2.4

Question: Discovery must settle the hosting platform (Q1), the model provider (Q2), the main language or framework (Q3) and the employee channel (Q4). Which would you settle first, and how would a channel that cannot display citations change the other choices?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not order the choices or does not consider how they depend on each other. | Orders the choices but does not connect the channel to the citation requirement. | Orders the choices, states that the channel and citation display constrain the model and hosting choices, and records each decision against M1. | Meets the ordering and dependency analysis and also proposes a decision record format the Client can sign at M1. |

**Verifying citations and hand-off before M2** [nice] · clause 2.2

Question: Two acceptance points apply: a citation to the policy for every answer, and a hand-off when the assistant is not confident or the employee asks for a person. How would you check both in staging before M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe a check for either point. | Describes a check for one point only, or checks without a pass condition. | Describes a check for both points with a pass condition, and includes a test where no policy supports the answer. | Meets the checks and also describes how the results are reported to the Client at M2. |

Red flags: Chooses a hosting platform, model provider or language before M1 with no documented reason.; Cannot say how a citation is kept for every answer.; Plans the hand-off as an afterthought after the assistant is built.

### Backend engineer

**Confidence-based hand-off trigger** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident. How would you define not confident so that the trigger can be tested in staging before M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no measurable definition, such as saying 'when it is unsure'. | Names a confidence signal but no threshold or test. | Names a confidence signal, a threshold to be set, and a test that shows the trigger fires below the threshold. | Meets the trigger definition and also describes how the threshold is tuned on pilot questions in P3. |

**Explicit request for a person** [MUST] · clause 2.2

Question: The hand-off must also happen when the employee asks for a person. How would you detect that request, and how would you separate it from a low-confidence hand-off in the logs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe how the request is detected. | Describes detection but does not separate it from the confidence trigger. | Describes detection of the request as its own trigger and logs the trigger type on every hand-off. | Meets the separation and also describes how the logged trigger types feed the admin view in W3. |

**Handover of conversation context to the HR agent** [nice] · clause 2.2

Question: When the hand-off happens, what does the HR agent receive from the assistant conversation, and how does that fit with the policy citations already shown to the employee?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not say what the HR agent receives. | Says the HR agent receives the conversation, with no detail on citations. | Names the conversation, the cited policy passages and the trigger type as what the HR agent receives. | Meets the list and also states how the handover avoids sending data the employee has not shared with the assistant. |

Red flags: Assumes a specific hosting platform or language before M1.; Cannot describe a test for the explicit request path.; Records no reason for a hand-off.

### Frontend engineer

**Unanswered-question view for HR** [MUST] · clause 2.3

Question: HR must see unanswered questions in the admin view. Which fields does each unanswered question show, and what action can HR take on it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name any field or action. | Names the question text only, or names fields without an action. | Names the question text, the time asked and the hand-off or no-citation reason, and an action to add or flag a policy. | Meets the fields and action and also describes how the list links back to the policy version it was checked against. |

**Policy version upload** [MUST] · clause 2.3

Question: HR will upload new versions of the 140 HR policy documents in the admin view. How would you show which version each answer cites, and what happens to answers that cite a superseded version?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe version tracking. | Describes an upload action but does not say how the cited version is shown. | Describes the upload, shows the cited version on each answer, and states how answers on a superseded version are flagged for review. | Meets the version handling and also describes a check that the upload is complete before it goes live. |

**Usability for HR at pilot sign-off** [nice] · clause 2.3

Question: The HR team signs off the pilot at M3. Which screens would you test with the HR team during Build, and what would you change if they cannot find the upload action?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name a screen or a test with HR users. | Names a screen to test but not a change if the upload is not found. | Names the upload and unanswered-question screens, a test with HR users, and a change to labelling or placement if the upload is not found. | Meets the test and also records the HR feedback as acceptance evidence for M3. |

Red flags: Cannot say how HR would know which policy version an answer used.; Designs the admin view without any action HR can take on an unanswered question.; Assumes the HR team will find the upload action without testing it.

### Integration engineer

**Making the assistant available on the chosen channel** [MUST] · clause 2.4

Question: The Client chooses the employee channel during Discovery (Q4). Once it is chosen, what checks would you run to confirm the assistant is available to employees on that channel before the P3 pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe a check. | Describes a check for one part, such as the connection, but not for the employee experience. | Describes checks for the connection, the employee message path and a citation shown on the channel, each with a pass condition. | Meets the checks and also describes how the channel setup is reproduced in staging before it goes live. |

**Separating employee access from the admin view** [MUST] · clause 2.4

Question: Employees reach the assistant on the channel the Client chooses in Discovery (Q4), and HR uses the admin view for unanswered questions and policy uploads. How would you keep the admin view out of employee reach on that channel, and what would you test to prove it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate the two audiences. | States that access is separated but does not say how. | Names a separate access route for HR and a check that employees cannot reach the admin view from the channel. | Meets the separation and also describes how access is reviewed before the pilot. |

**Monitoring the channel during the pilot** [nice] · clause 2.4

Question: The pilot runs in P3 with the HR team. What would you monitor on the channel during the pilot, and how would you handle an outage?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name anything to monitor. | Names monitoring but no response to an outage. | Names availability and message failure monitoring and a response plan that tells HR when the channel is down. | Meets the monitoring and response and also reports channel results to the M3 sign-off. |

Red flags: Starts channel work before the Client has chosen the channel.; Says the admin view is reachable only by policy with no technical separation.; Cannot describe how an outage would reach the HR team.

### ML engineer

**Retrieval over the 140 HR policy documents** [MUST] · clause 2.1

Question: The assistant answers from the Client's 140 HR policy documents. How would you prepare those documents for retrieval, and how would you keep the policy version each passage came from?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe how the documents are prepared or versioned. | Describes preparation without keeping the source version. | Describes splitting the documents into passages, indexing them, and storing the policy and version with each passage. | Meets the preparation and also describes how a changed version is re-indexed without a full rebuild. |

**A citation for every answer** [MUST] · clause 2.1

Question: Every answer must carry a citation to the policy it came from. What does the assistant return when no passage supports the answer, and how does that connect to the hand-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not say what is returned when no passage supports the answer. | Says it returns no answer, without a link to the hand-off. | States that no answer without a supporting passage is returned, and that the case goes to the hand-off trigger. | Meets that behaviour and also describes how the citation is checked against the passage before it is shown. |

**Confidence signal for the hand-off** [nice] · clause 2.1

Question: The hand-off must trigger when the assistant is not confident. Which signal would the answering component produce for that trigger, and how would you test it against HR questions?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name a signal. | Names a signal with no test against HR questions. | Names a signal such as a retrieval match score or agreement between passages, and a test against a labelled set of HR questions. | Meets the signal and test and also reports how the signal's errors are tracked during the pilot. |

**Evaluation set for the pilot** [nice] · clause 2.1

Question: M3 needs the HR team to sign off the pilot. What evaluation set would you build from HR questions before M2, and what accuracy and citation rate would you report?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe an evaluation set. | Describes a set without a measure. | Describes a labelled set of HR questions, reports answer accuracy and citation rate, and sets the targets with HR before M2. | Meets the set and measures and also describes how the set grows with pilot questions. |

Red flags: Plans answers that have no citation.; Cannot say how a policy version is tracked for each passage.; Proposes a model provider before M1 with no reason.

### QA engineer

**Test plan covering each workstream** [MUST] · clause 2.1

Question: The SOW defines four assistant workstreams: the answering assistant with citations, the hand-off, the admin view and the channel. How would you structure a test plan so that each one has acceptance tests before M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not structure the plan by workstream. | Lists the workstreams but has no acceptance tests for them. | Structures the plan by workstream, with at least one acceptance test per workstream and a pass condition. | Meets the structure and also maps each test to the M2 or M3 milestone it supports. |

**Acceptance checks for citations and hand-off** [MUST] · clause 2.2

Question: Every answer must carry a policy citation, and the assistant must hand off when it is not confident or the employee asks for a person. Which staging tests would you run for both points before M2, and how would you test the case where no policy supports the answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe a test for either point. | Describes a test for one point only, or tests without a pass condition. | Describes a test for both points with a pass condition, including a case where no policy supports the answer. | Meets the tests and also describes how the results are reported to the Client at M2. |

**Pilot test evidence for M3** [nice] · clause 2.3

Question: The HR team signs off the pilot at M3. What test evidence would you hand over for the admin view and the channel, and how would you show that it is complete?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name any test evidence for the admin view or the channel. | Names test evidence for one of the two but no completeness check. | Names test evidence for both the admin view and the channel, and a completeness check against the pilot acceptance list. | Meets the evidence and check and also shows how the evidence is reviewed with HR before the M3 sign-off. |

Red flags: Plans the test plan without pass conditions.; Cannot say how the case with no supporting policy is tested.; Leaves acceptance testing until after Build is complete.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Delivery manager has the phases, milestones M1 to M3 and open decisions Q1 to Q4 in one tracker. | Tracker lists P1 to P3, M1 to M3 and Q1 to Q4, each with an owner and a status. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Decision log and review points agreed with the Orbitline project manager. | Shared decision log with owners for each of Q1 to Q4, confirmed by both project managers. | W5 |
| End of week 2 | Fri 12 Mar 2027 | M1 readiness is checked before Discovery closes. | Readiness record showing Q1 to Q4 decided or escalated, with the escalation trigger named. | P1 |
| Day 30 | Tue 30 Mar 2027 | Load is compared with the staffing plan for Build. | Actual FTE by role and phase compared with the plan, and any change raised to the Client. | P2 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Tech lead has the milestones and the four open decisions in view. | Reading note listing M1 to M3 and Q1 to Q4 with the phase each one belongs to. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Component boundaries for answering, hand-off and admin are drafted. | Boundary note naming the components and the data passed between them, including the citation and the confidence signal. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Discovery choices are settled in dependency order for M1. | Decision record for hosting, model provider, language and channel, each tied to M1. | P1 |
| Day 30 | Tue 30 Mar 2027 | Checks for citations and hand-off are defined before M2. | Staging check plan with a pass condition for both acceptance points. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Backend engineer knows the two hand-off triggers and that the not-confident threshold is still to be set. | Written note of the two triggers from clause 2.2, with the threshold marked as open. | W2 |
| End of week 1 | Fri 19 Mar 2027 | A proposed confidence threshold and its staging test are drafted. | Proposal naming the confidence signal, the threshold and the test that shows the trigger fires below it. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Hand-off trigger logic and trigger-type logging are ready for staging. | Test cases for the low-confidence and explicit-request paths pass, and each hand-off is logged with its trigger type. | P2 |
| Day 30 | Tue 13 Apr 2027 | The contents of the hand-off to the HR agent are agreed. | Agreed list of what the HR agent receives, including the cited passages and the trigger type. | W2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Frontend engineer has the admin requirements for unanswered questions and policy uploads. | Summary listing the fields and HR actions for unanswered questions and the upload action. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Draft admin screens are reviewed with the HR lead. | Draft screens showing the cited policy version and the flag action, reviewed with the HR lead. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Flagging of answers on a superseded policy version is designed. | Design note showing how answers that cite a superseded version are flagged for review. | W3 |
| Day 30 | Tue 13 Apr 2027 | Usability of the upload and unanswered-question screens is tested with HR users. | Test notes with any changes to labelling or placement recorded. | W3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Integration engineer knows the employee channel is not yet chosen. | Note recording Q4 as open, with the owner who will confirm the choice. | W4 |
| End of week 1 | Fri 19 Mar 2027 | The access separation between HR and employees is drafted. | Access design showing separate routes for the HR admin view and for employees on the channel. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Channel checks are set with pass conditions. | Check list covering the connection, the message path and citation display, each with a pass condition. | W4 |
| Day 30 | Tue 13 Apr 2027 | Pilot monitoring and the outage response are agreed for the pilot. | Plan naming availability and message failure monitoring and who in HR is told when the channel is down. | P3 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | ML engineer knows the 140 HR policy documents and the citation rule. | Summary of clause 2.1 that restates the citation requirement. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Policy documents are prepared for retrieval with the version kept for each passage. | Index sample showing the policy and version stored with each passage. | P2 |
| End of week 2 | Fri 26 Mar 2027 | The behaviour for questions with no supporting passage is defined and linked to the hand-off. | Test case where no passage supports an answer returns no answer and routes to the hand-off trigger. | W1 |
| Day 30 | Tue 13 Apr 2027 | An evaluation set of HR questions is built with targets agreed with HR. | Labelled question set and accuracy and citation-rate targets signed off by HR before M2. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | QA engineer has the four assistant workstreams and the acceptance points in view. | Test plan outline with one section for each of the four workstreams. | P2 |
| End of week 1 | Fri 19 Mar 2027 | The test plan is structured by workstream with pass conditions. | Plan with at least one acceptance test per workstream and a pass condition for each. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Staging checks for citations and hand-off are run before M2. | Results record showing a pass or fail outcome for the citation and hand-off checks. | P2 |
| Day 30 | Tue 13 Apr 2027 | Test coverage for the pilot is confirmed before the M3 sign-off. | Coverage check against the pilot acceptance list, reviewed with HR. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 4.5 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
