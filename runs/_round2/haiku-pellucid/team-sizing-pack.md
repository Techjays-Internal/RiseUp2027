# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:36 · model `haiku`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **37.5 person-weeks** (the SOW gives no estimate).
- Peak: **7.25 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | senior | · | 1.5 | · | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.25 | 3.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 3 |
| **Team FTE** | | **2** | **7.25** | **2.25** | **37.5** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Language model provider:** Which language model provider will the assistant use? (blocks: ML engineer, Backend engineer)
- **Hosting platform:** Which hosting platform will the assistant run on? (blocks: DevOps engineer, Backend engineer, Frontend engineer)
- **Main language or framework:** Which main language or framework will the build use? (blocks: Backend engineer, Frontend engineer, ML engineer)
- **Employee channel:** Which channel will employees use to reach the assistant? (blocks: Integration engineer)
- **Engineering team size:** How many engineers will the team have, as sized at discovery? (blocks: Backend engineer, Frontend engineer, ML engineer, Integration engineer, QA engineer)

## Workstreams found in the SOW

- **W1 Policy-answering assistant with citations** (ML engineer, L, P2) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to HR agent** (Backend engineer, M, P2) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 Admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel availability** (Integration engineer, M, P2) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Pilot with HR team** (QA engineer, S, P3) · clause 3  
  > M3: Pilot with the HR team signed off
- **W6 Project management** (Delivery manager, M, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Gate control across M1, M2 and M3** [MUST] · clause 4.1

Question: The Pellucid People Helpdesk Assistant plan has three gates: M1 (channel, hosting and model choice agreed), M2 (assistant answering in staging) and M3 (pilot with the HR team signed off). How would you track each gate, and what would you do if M1 is not agreed by the end of Discovery while Build staffing is already planned?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the gates but gives no tracking method, or says progress will be watched without naming who checks what and when. | Names M1, M2 and M3 and a tracking method, but does not say what happens to the Build start if M1 slips. | Names M1, M2 and M3 and the evidence for each (a recorded M1 decision, a staging check for M2, the HR team's sign-off for M3). Says the Build start depends on M1 and names who decides whether to hold or re-plan. | Meets the three bar, and also gives a re-plan option with its effect on the Build end date and the fixed role loads, and names the escalation path to the Client's project manager. |

**Team sizing and capacity checks** [MUST] · clause 4.1

Question: Orbitline provides an engineering team sized at discovery, but the team size (Q5) is still open. The plan peaks at 7.25 FTE in Build. How would you confirm the team size, and what would you check before accepting a headcount change?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts a headcount without checking it, or cannot explain where the 7.25 FTE Build peak comes from. | Checks the total headcount but does not compare it with the per-phase loads for each role. | Compares the confirmed headcount with each phase's team FTE (Build peak 7.25, Discovery 2.0, Pilot 2.25) and with the fixed loads for the tech lead and delivery manager. States the change request needed if they differ. | Meets the three bar, and also states the effect of a one-person change on the Build peak and the Build end date, and names who signs off the change. |

**Managing open decisions** [nice] · clause 4.1

Question: The language model provider (Q1), hosting platform (Q2), main language or framework (Q3), employee channel (Q4) and team size (Q5) are all open. Which of these must be closed before M1, and how would you record and track them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats all open items as equal, or cannot say which ones gate M1. | Lists the open items and says which gate they belong to, but has no owner or record for each. | Names which open items must close for M1 and which can wait for Build, gives an owner and a record for each (for example, an open-question log), and states how a closed item is confirmed. | Meets the three bar, and also identifies which open decisions interact (for example, the language choice constraining the provider options) and sets an order for closing them. |

Red flags: Commits to a language model provider, hosting platform, main language or framework, or employee channel as settled before those decisions are recorded.; Treats the 7.25 FTE Build peak as fixed without checking it against the open team size.; Proposes a date for M2 or M3 without a recorded M1 decision.; Cannot say who signs off M1 or M3.

### Tech lead

**Answers that always carry a policy citation** [MUST] · clause 2.1

Question: The assistant must answer employee questions from the Client's 140 HR policy documents, with a citation to the policy for every answer. How would you design the answer path so that no answer is returned without a citation, and how would you test that before M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes answers without mentioning citations, or says citations will be added later. | Says every answer needs a citation but gives no check that enforces it or no test that shows it in staging. | States that an answer with no matching policy is refused rather than given without a citation, names the test that shows this, and says the test is run in staging before M2. | Meets the three bar, and also explains how a citation links to a specific policy version, and how the test covers answers drawn from several policies. |

**Hand-off trigger design** [MUST] · clause 2.2

Question: Hand-off to an HR agent happens when the assistant is not confident or the employee asks for a person. How would you define 'not confident' for this assistant before M2, and how would you verify that a request for a person always triggers hand-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes hand-off only as a fallback, with no separate trigger for a person request. | Names both triggers but gives no definition of 'not confident' or no test for either. | Names both triggers separately, defines what 'not confident' is measured on, and states a staging test for each, including a person request made during an answer. | Meets the three bar, and also explains how the threshold is set and reviewed against the unanswered-question data HR sees in the admin view. |

**Decisions needed for M1** [MUST] · clause 2.4

Question: M1 must agree the channel, hosting and model choice, and the channel is the one the Client chooses during discovery (Q4). Which technical decisions must be made before the assistant can be available to employees, and what evidence would you give that each one is sound?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists decisions without saying why each one is needed for availability. | Names the channel, hosting and model decisions but gives no criteria for each. | Names the channel, hosting and model decisions, links each to the workstream it blocks, and states the evidence used to confirm it (for example, a written comparison of options against the requirements). | Meets the three bar, and also identifies which decisions constrain each other and proposes an order that avoids rework. |

**Admin changes that keep citations correct** [nice] · clause 2.3

Question: HR can upload new policy versions in the admin view. When a new version replaces an old one, how would you keep answers already given tied to the version they cite, and how would you show HR which version an answer now uses?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes uploads without a versioning approach. | Says old versions should be kept but does not explain how answers stay linked to the version they cite. | Explains that each answer keeps a reference to the policy version it cites, that a new version does not change earlier answers, and that HR can see which version is current. | Meets the three bar, and also covers how HR is told which unanswered questions a new version may now answer. |

Red flags: Names a language model provider, hosting platform, framework or employee channel as fixed before M1 has agreed it.; Designs the answer path without a way to refuse an answer that has no citation.; Defines 'not confident' only as an outcome, with no measure or check before M2.; Proposes an admin upload that overwrites a policy version in place.

### Backend engineer

**Hand-off trigger logic** [MUST] · clause 2.2

Question: The hand-off to an HR agent fires when the assistant is not confident or the employee asks for a person. What signals would you use to decide 'not confident' in the Pellucid assistant, and how would you test that a request for a person triggers hand-off even while an answer is in progress?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes hand-off only as a fallback, or does not separate the two triggers. | Names both triggers but gives no way to test them, or no handling for a request that arrives mid-answer. | Names both triggers separately, states what 'not confident' is measured on, and describes a staging test for each, including a person request made mid-answer. | Meets the three bar, and also explains how the hand-off passes the conversation and the cited policy context to the HR agent so the employee does not repeat themselves. |

**Building hand-off while decisions are open** [MUST] · clause 2.2

Question: The language model provider (Q1), hosting platform (Q2), main language or framework (Q3) and team size (Q5) are not yet decided. Which hand-off work can start now, which is blocked, and who decides each blocker?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts building without asking about the open decisions, or cannot name the blockers. | Lists the open decisions but does not separate work that can start from work that is blocked. | Separates work that can start now from work blocked by Q1, Q2, Q3 or Q5, and names the decision owner for each blocker. | Meets the three bar, and also designs the hand-off interfaces so they do not depend on the provider choice, and sets the decision deadline against the M1 gate. |

**Testing hand-off in staging** [nice] · clause 2.2

Question: M2 is the assistant answering in staging. How would you show, before the pilot, that both hand-off triggers work in staging and that each hand-off reaches an HR agent?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says hand-off will be tested without naming a test, or plans to test it only in the pilot. | Names a staging test for one trigger but not the other. | Names a staging test for both triggers and for the hand-off reaching an HR agent, and states the result that counts as a pass. | Meets the three bar, and also keeps a log of each hand-off test that the tech lead and HR can review at the M2 gate. |

Red flags: Assumes a language model provider, hosting platform or main language before Q1, Q2 or Q3 is answered.; Treats hand-off as a single fallback with no trigger for a person request.; Cannot say how a hand-off is verified in staging before M2.; Plans hand-off work that depends on the team size before Q5 is closed.

### Frontend engineer

**Unanswered-question view for HR** [MUST] · clause 2.3

Question: HR must be able to see unanswered questions in the admin view. What would the list show for each unanswered question, and how would you keep it current as the assistant answers questions in staging?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the view without saying what HR can see for each question. | Names the question text and when it was asked, but does not explain how the list is kept current. | States what each item shows (question, time asked, the policy search result or lack of one) and how the list updates as staging answers come in. | Meets the three bar, and also explains how HR can act on an item, such as flagging it for a policy update, and how the view stays correct across hand-offs. |

**Policy version upload flow** [MUST] · clause 2.3

Question: When HR uploads a new version of one of the 140 HR policy documents, how would you show which version each answer cites, and what does HR see while the new version is being processed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes uploading without showing version status. | Says versions are shown but does not say what HR sees while processing or how old answers are handled. | States that each answer's cited version is shown, that the previous version is kept, and what HR sees during processing (for example, a pending state and a clear success or failure). | Meets the three bar, and also explains how HR can compare two versions of a policy and confirm that the new version is live before it is used in answers. |

**Building the admin view while decisions are open** [nice] · clause 2.3

Question: The hosting platform (Q2), main language or framework (Q3) and team size (Q5) are open. What must be decided before the admin view is built, and what can be designed in the meantime?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts building without naming the open decisions. | Names the open decisions but cannot say which design work can proceed. | Separates the screen and data design that can proceed now from the build choices blocked by Q2, Q3 and Q5, and names the decision owner for each. | Meets the three bar, and also keeps the view's design independent of the framework choice so the decision does not force a redesign. |

Red flags: Chooses a framework or hosting platform for the admin view before Q2 and Q3 are decided.; Designs a policy upload that overwrites the previous version without keeping it.; Describes the unanswered-question view with no way for HR to act on the items.; Cannot say what HR sees while an upload is being processed.

### Integration engineer

**Employee channel availability** [MUST] · clause 2.4

Question: The assistant must be available to employees on the channel the Client chooses during discovery, and that channel is still open (Q4). What would you check about the channel before M1 to confirm that every employee who is meant to use the assistant can reach it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes availability without naming any check on the channel or the employee group. | Names one check, such as whether the channel is usable, but not whether the intended employee group can reach the assistant. | Names checks for channel access, for the intended employee group, and for how an employee starts a conversation, and states the result needed before M1. | Meets the three bar, and also explains how gaps in access are reported back to the Client and how they affect the M1 decision. |

**Channel path tested in staging** [MUST] · clause 2.4

Question: M2 is the assistant answering in staging. How would you show that a question sent through the chosen channel reaches the assistant and that the answer comes back before the pilot starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the channel will be tested without describing a test. | Describes a test of the question path but not the answer return, or tests only the pilot. | Describes a staging test that sends a question through the chosen channel, confirms it reaches the assistant, and confirms the answer returns, with the result logged. | Meets the three bar, and also covers failure cases (channel down, delayed answer) and states how each is handled and reported at the M2 gate. |

**Sequencing work around the open channel decision** [nice] · clause 2.4

Question: The channel decision (Q4) and the team size (Q5) are open. How would you sequence the integration work so that nothing is built to a channel that might change?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts channel build work without referring to the open decision. | Says the work waits for the decision but does not say which parts can start. | Separates the channel-independent work that can start now from the channel-specific work that waits for Q4, and states how Q5 changes the plan. | Meets the three bar, and also proposes an isolation layer so the channel can change later without rebuilding the assistant's answer path. |

Red flags: Names a channel or messaging product as decided before Q4 is closed.; Cannot describe how employee access to the assistant is checked.; Plans the channel test only for the pilot, not for staging at M2.; Builds channel-specific parts before the channel decision is made.

### ML engineer

**Citation on every answer** [MUST] · clause 2.1

Question: Every answer from the assistant must cite the HR policy it came from, across the Client's 140 HR policy documents. What would you check to show that a question with no matching policy is refused rather than answered without a citation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes citations without saying how a missing match is handled. | Says unmatched questions are refused but gives no check that shows the refusal in staging. | States that a question with no matching policy is refused, names the test that shows it, and states that each answer carries the policy it cites. | Meets the three bar, and also covers near-matches (a question that matches only part of a policy) and explains how each case is tested. |

**Answer accuracy against HR policies** [MUST] · clause 2.1

Question: Before M2, how would you measure whether the assistant answers employee questions correctly from the HR policies, and what would you do with an answer that cites the wrong policy?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes accuracy without naming a measure. | Names a measure, such as a set of test questions, but does not say what happens to a wrong citation. | Names a test set drawn from the HR policies, the measure used (correct answer and correct citation), and the action for a wrong citation, which is recorded and fixed before M2. | Meets the three bar, and also has HR review a sample of answers and explains how the review feeds back into the test set. |

**Model choice criteria for M1** [nice] · clause 2.1

Question: The language model provider (Q1) must be agreed at M1, and the main language or framework (Q3) is also open. What criteria would you put in front of the Client to compare options?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no criteria, or only says the choice will be made later. | Names one or two criteria, such as cost or quality, without linking them to citations or HR policy answers. | Names criteria that include citation support, answer accuracy on the HR policies, and fit with the open language decision (Q3), and states how options are compared. | Meets the three bar, and also explains how the comparison will be rerun if Q3 changes and how the criteria are weighted with the Client. |

Red flags: Names a language model provider as the choice before M1 has agreed it.; Accepts an answer with no citation as acceptable.; Measures accuracy only on a few handpicked questions with no HR review.; Cannot say how a wrong citation is recorded or fixed.

### QA engineer

**Pilot test plan for the HR team** [MUST] · clause 3

Question: M3 is a pilot with the HR team, signed off by them. How would you set up the pilot so that the sign-off rests on recorded evidence, and what would you record?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the pilot without naming a test or pass criteria. | Names pilot tests but does not say what counts as a pass or who checks the results. | Names the pilot tests, the pass criteria (for example, answers with correct citations and hand-offs that reach an HR agent), and the record HR signs at M3. | Meets the three bar, and also covers how issues found in the pilot are triaged, and how the pilot results are shown to HR before sign-off. |

**Pilot coverage of citations and hand-offs** [MUST] · clause 3

Question: The pilot runs after M2, when the assistant is answering in staging. Which cases must the pilot cover so that the HR team can sign off on citations and hand-offs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the pilot without naming the cases it covers. | Names one of citations or hand-offs but not both. | Names cases for both citations (answers with a citation, questions with no matching policy refused) and hand-offs (not-confident trigger, request for a person), and says how each is run with the HR team. | Meets the three bar, and also includes repeated questions across policy versions and explains how coverage is shown to HR before M3. |

**QA capacity across Build and Pilot** [nice] · clause 3

Question: The plan has QA at 0.75 FTE in Build and 0.25 FTE in Pilot, and the team size (Q5) is still open. How would you use that capacity, and what would you change if the team size changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not refer to the planned QA loads. | Refers to the planned loads but does not say how the capacity is used across Build and Pilot. | States how the 0.75 FTE in Build and 0.25 FTE in Pilot are used, which tests fall in each phase, and what changes if Q5 changes the team size. | Meets the three bar, and also explains how the capacity is checked against the developer headcount and raised with the delivery manager as a change request. |

Red flags: Treats the pilot as a sign-off with no test plan or pass criteria.; Assumes the HR team's sign-off can be given without a recorded result.; Plans QA capacity without reference to the planned Build and Pilot loads.; Leaves citations or hand-offs out of the pilot scope.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Holds a log of open questions Q1 to Q5, with an owner and the gate each one blocks. | Open-question log filed in the project record, with an owner against each item. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Agrees the M1 decision record format with the Client's project manager, covering channel, hosting and model choice. | Agreed template with named decision-makers on the Client side. | P1 |
| End of week 2 | Fri 12 Mar 2027 | M1 decisions are recorded, and team size is either confirmed or a change request is raised. | Signed M1 record, and either a confirmed team size or a filed change request. | W6 |
| Day 30 | Tue 30 Mar 2027 | Build staffing is tracked against the per-phase loads, with M2 status visible to the Client. | Status report showing each role's load against the Build plan and the M2 gate status. | P2 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Can state each workstream and its source clause, from the Client's HR assistant scope. | Written summary of the six workstreams and their clauses, reviewed by the delivery manager. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has a written position on the M1 channel, hosting and model choices, with the reasons for each. | Decision memo with options, criteria and a recommendation, filed before M1. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Agrees the citation rule and the two hand-off triggers before Build starts. | Agreed rule list covering citation refusal, not-confident trigger and person-request trigger. | P2 |
| Day 30 | Tue 30 Mar 2027 | Runs a staging readiness review against the M2 milestone. | Review record covering citations, hand-offs and channel reach, with open issues assigned. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Knows which open questions block hand-off work (Q1, Q2, Q3 and Q5) and who owns each. | Written list of blockers with owners, agreed with the tech lead. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Has a written trigger specification for the two hand-off triggers. | Trigger specification covering 'not confident' and the request for a person. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Tests both triggers with stand-in inputs before the assistant is in staging. | Recorded test results for both triggers, including a person request made mid-answer. | P2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off works in staging for both triggers, and reaches an HR agent. | Staging run log showing each trigger and the hand-off reaching an HR agent. | W2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Knows which open decisions block the admin view (Q2, Q3 and Q5) and who owns each. | Written list of blockers with owners, agreed with the tech lead. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Has a screen specification for the unanswered-question list and the policy upload. | Agreed specification showing the fields in each list item and the upload states. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Upload flow keeps the previous policy version and shows which version each answer cites. | Test showing a new upload keeps the earlier version and the citation reference. | P2 |
| Day 30 | Tue 13 Apr 2027 | Admin view is available to HR in staging for review. | HR walkthrough note from staging, with any issues logged. | W3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Knows the channel options under Q4 and who owns the decision. | List of channel options with the decision owner, agreed with the delivery manager. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Has a checklist for confirming employee access on the chosen channel. | Checklist covering channel access, the intended employee group and how a conversation starts, agreed with the tech lead. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Sequence of integration work is set, with channel-independent work separated from channel-specific work. | Work plan showing which items wait for Q4. | P2 |
| Day 30 | Tue 13 Apr 2027 | A question sent through the chosen channel reaches the assistant in staging and the answer returns. | Logged staging test of the full question and answer path on the chosen channel. | W4 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Knows that Q1 (language model provider) and Q3 (main language or framework) are open and which M1 decisions depend on them. | Written note of the dependencies, agreed with the tech lead. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Has a set of criteria for comparing model options at M1. | Comparison criteria covering citation support, accuracy on HR policies and fit with the language decision. | P1 |
| End of week 2 | Fri 26 Mar 2027 | A question with no matching policy is refused rather than answered without a citation. | Recorded test showing a refusal for an unmatched question and a citation on each matched answer. | W1 |
| Day 30 | Tue 13 Apr 2027 | Answer accuracy against the HR policies is measured in staging, with results reviewed by HR. | Results report with the test set, the accuracy measure and HR's review notes. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Knows the pilot scope agreed with the HR team and the M3 sign-off requirement. | Pilot scope note confirmed with the HR team contact. | W5 |
| End of week 1 | Fri 19 Mar 2027 | Has a pilot test plan with pass criteria for citations and hand-offs. | Test plan with the pass criteria and the record HR will sign. | W5 |
| End of week 2 | Fri 26 Mar 2027 | QA capacity for Build and Pilot is planned against the 0.75 FTE and 0.25 FTE loads. | Capacity plan showing which tests fall in Build and which in Pilot, agreed with the delivery manager. | P2 |
| Day 30 | Tue 13 Apr 2027 | Pilot results are ready for HR review ahead of M3 sign-off. | Pilot results pack with the test outcomes and open issues, shared with the HR team. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 5.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
