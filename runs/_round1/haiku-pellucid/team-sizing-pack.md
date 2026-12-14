# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:27 · model `haiku`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **50 person-weeks** (the SOW gives no estimate).
- Peak: **8.5 FTE** in P2.
- Roles to fill: 8. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Data engineer | senior | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| Frontend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | senior | · | 1.5 | 1.5 | 9 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 1 | 0.5 | 5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 3 |
| **Team FTE** | | **2** | **8.5** | **6** | **50** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Technology stack:** Which technology stack will be used for the assistant? The SOW says it will be decided in Discovery (5.1). (blocks: Tech lead, Backend engineer, Frontend engineer, ML engineer)
- **Hosting:** Where will the assistant be hosted? The SOW says hosting will be decided in Discovery (5.1). (blocks: DevOps engineer)
- **Language model provider:** Which language model provider will be used? The SOW says it will be decided in Discovery (5.1). (blocks: ML engineer)
- **Employee channel:** Which channel will employees use to reach the assistant? The Client chooses it during discovery (2.4). (blocks: Integration engineer)
- **Engineering team size:** How large will the engineering team be and which roles does it include? The SOW says it will be sized at discovery (4.1). (blocks: Tech lead)

## Workstreams found in the SOW

- **W1 Policy-grounded employee assistant with citations** (ML engineer, L, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Load and version the 140 HR policy documents** (Data engineer, M, P2) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W3 Hand-off to HR agent** (Backend engineer, M, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W4 Admin view for HR** (Frontend engineer, M, P2) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W5 Assistant availability on the Client's chosen employee channel** (Integration engineer, M, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W6 Project management** (Delivery manager, M, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.
- **W7 Pilot with HR team** (QA engineer, S, P3) · clause 3  
  > M3: Pilot with the HR team signed off

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone planning against the phase gates** [MUST] · clause 4.1

Question: The Pellucid People Helpdesk Assistant ends Discovery at M1 (channel, hosting and model choice agreed) and Build at M2 (assistant answering in staging). Discovery's open decisions are not yet made. How would you plan so M1 does not slip and Build can still start on time?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans by activity list only; names no dependency on M1 and no owner for the open decisions. | Names M1 and M2 and at least one dependency, but gives no decision date or escalation route for the open choices. | Names M1, M2 and M3 as gates; ties each open decision to a dependency and a resolution date; states what happens to Build if M1 slips. | Meets the three-level bar and also identifies which Build work can start before M1 and which cannot, and names a fallback for M2 if M1 is late. |

**Confirming engineering team size against the plan** [MUST] · clause 4.1

Question: The SOW says the Orbitline engineering team is sized at discovery, and the staffing plan peaks at 8.5 FTE in Build. How would you confirm that sizing with the Client and staff it role by role?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Accepts the team size as given and does not check it against the staffing plan. | Checks total headcount against the plan but does not tie roles to workstreams or phases. | Confirms each role against its workstream and phase load, states which roles start at the beginning of Build, and sets an interview-by date for each role. | Meets the three-level bar and also flags roles whose interview-by date is at risk and proposes how to protect it. |

**Pilot readiness and HR sign-off tracking** [nice] · clause 4.1

Question: M3 is the Pilot with the HR team, signed off. What would you track during Build and Pilot to make sure that sign-off happens on the planned schedule?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention HR sign-off in the plan. | Names the M3 sign-off but no measures to track it. | Tracks named Pilot entry criteria, HR team availability and an agreed sign-off date, each with a named owner. | Meets the three-level bar and also runs a sign-off dry run with HR before Pilot starts and defines the trigger for a re-plan. |

Red flags: Plans Build with no link to M2 (assistant answering in staging).; Fixes the team size before the engineering team has been sized at discovery.; Writes the channel, hosting or model choice into the plan as decided before Discovery settles them.

### Tech lead

**Architecture for policy-grounded answers with citations** [MUST] · clause 2.1

Question: Every answer from the assistant must cite the HR policy it came from, across the Client's 140 HR policy documents. Before the stack is chosen in Discovery, how would you design the answer path so each citation can be traced to a document and version?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no mechanism for citations, or accepts an answer with no source. | Names citation as a requirement but gives no design that links an answer to policy text. | Describes how each answer is traced to a policy document and version, names the choices left open for Discovery, and states how citation will be tested. | Meets the three-level bar and also separates what the SOW fixes from what Discovery decides, and explains how a new policy version changes which citations are valid. |

**Testable hand-off design** [MUST] · clause 2.2

Question: The assistant hands off to an HR agent when it is not confident or when an employee asks for a person. How would you define 'not confident' so that the hand-off can be tested before the model is chosen?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not define confidence, or treats the hand-off as optional. | Names a confidence threshold but no way to test or set it. | Defines both triggers (low confidence and an explicit request for a person), states how each is observed or measured, and names how the threshold will be tuned during Pilot. | Meets the three-level bar and also defines what context the HR agent receives and the test cases that must pass before staging. |

**Sizing and role confirmation across phases** [nice] · clause 4.1

Question: The SOW says the engineering team is sized at discovery, and the tech lead role is fixed at 1.0 FTE in every phase. What must be confirmed about the engineering roles before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention team sizing. | Mentions sizing but lists no roles to confirm. | Lists which roles must be confirmed in Discovery against the workstreams, and names who signs off the team size with the Client. | Meets the three-level bar and also identifies which decisions would change the team size and how the team would be re-sized if scope changes. |

Red flags: Names a specific language model, hosting platform or employee channel as decided before Discovery (open questions Q1, Q3, Q4).; Treats the engineering team size as known when it is still open (open question Q5).; Cannot separate fixed SOW requirements from open decisions.

### Backend engineer

**Hand-off trigger logic** [MUST] · clause 2.2

Question: The hand-off to an HR agent fires when the assistant is not confident or when an employee asks for a person. How would you detect an explicit request for a person in an employee's message and route it without losing the question?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe any detection of a request for a person. | Names a detection method but not what happens to the employee's question. | Describes how an explicit request is detected, how both triggers route to an HR agent, and how the original question is kept. | Meets the three-level bar and also describes how a missed or ambiguous request is detected and corrected. |

**Context handover to the HR agent** [MUST] · clause 2.2

Question: When a hand-off happens, the HR agent needs the employee's question and the policy matches the assistant found. What would you pass across, and how would HR see it in the admin view built under 2.3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes the hand-off with no context. | Passes the question but not the policy matches. | Passes the question, the policy matches with their citations, and the reason for hand-off, and confirms that the admin view shows the same record. | Meets the three-level bar and also defines how the context is limited to what HR needs and how it is recorded for later review. |

**Hand-off reliability during Pilot** [nice] · clause 2.2

Question: During the Pilot with the HR team, every hand-off must reach an HR agent. How would you verify that none are dropped, and what would you log for each one?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe any verification of hand-offs. | Plans to check hand-offs but does not say how a dropped one would be found. | Logs each hand-off with its trigger and outcome, and runs a reconciliation between assistant events and HR agent receipts. | Meets the three-level bar and also sets an alert for any hand-off without an outcome within an agreed time. |

Red flags: Uses a specific model's confidence output as the hand-off trigger before the language model is chosen (open question Q3).; Designs the hand-off around one employee channel before the Client has chosen it (open question Q4).; Cannot say how a dropped hand-off would be detected.

### Data engineer

**Loading and versioning the 140 policy documents** [MUST] · clause 2.1

Question: The assistant must answer from the Client's 140 HR policy documents. How would you load all 140, record a version for each, and keep an earlier version retrievable when HR uploads a new one?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes loading the documents with no version record. | Records a version but does not say how earlier versions are kept or retrieved. | Describes loading all 140 with a version identifier for each, and keeps prior versions retrievable for citation and audit. | Meets the three-level bar and also explains how a document update is checked for changed or removed sections before it replaces the live version. |

**Traceable citations to policy and version** [MUST] · clause 2.1

Question: Every answer needs a citation to the policy. Given a citation in an answer during Pilot, what must you be able to show about the document, the version and the section it came from?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot say what a citation must point to. | Names the document but not the version or section. | Shows document, version and section for any citation, and can reproduce the source text the answer used. | Meets the three-level bar and also shows that a citation still resolves after a later policy version is uploaded. |

**Checks on each policy load** [nice] · clause 2.1

Question: What checks would you run on each load of the 140 documents before Build reaches staging, and what stops a bad load from reaching the assistant?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes no checks on loaded content. | Proposes checks but no gate that stops a bad load. | Names checks for completeness (all 140 present) and readability, and a gate that blocks a failed load from going live. | Meets the three-level bar and also reports load results to HR in a form they can act on. |

Red flags: Proposes loading policies without keeping their versions.; Says citations can be added after the assistant is working.; Names a storage or document product before Discovery settles the stack (open question Q1).

### Frontend engineer

**Unanswered-question view for HR** [MUST] · clause 2.3

Question: The admin view lets HR see unanswered questions from employees. How would you present them so HR can decide which policy gap to fix first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Shows unanswered questions with no ordering or context. | Shows the questions with a count or ordering, but no link to the policy they relate to. | Shows each unanswered question with its frequency, the closest policy and its version, and an action HR can take. | Meets the three-level bar and also groups similar questions and shows whether a fix has resolved them. |

**Policy version upload flow** [MUST] · clause 2.3

Question: HR must be able to upload new policy versions from the admin view. Describe the upload flow, including what HR sees when a document is rejected and which version is live after an upload.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes upload with no rejection case or no indication of the live version. | Covers rejection but does not show which version is live. | Covers validation with a clear rejection message, a confirmation step, and a display of the live version and its effective date. | Meets the three-level bar and also shows how the previous version stays available and how HR can roll back. |

**Usability for the HR team** [nice] · clause 2.3

Question: The admin view will be used by the HR team, not by engineers. How would you test that they can complete both tasks without help?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans no testing with HR users. | Plans a review with HR but no task-based test. | Plans a session where HR users complete both tasks unaided, with recorded results and fixes. | Meets the three-level bar and also measures time to complete each task and re-tests after changes. |

Red flags: Builds the admin view around a specific framework before the stack is chosen (open question Q1).; Lets HR upload a policy without showing which version is live.; Designs the admin view for engineers rather than the HR team.

### Integration engineer

**Connecting the assistant to the chosen employee channel** [MUST] · clause 2.4

Question: Employees will reach the assistant on the channel the Client chooses during Discovery, which is still open (open question Q4). How would you scope the integration now, and what would you need to know to finish it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot say what the integration would need. | Lists integration needs in general terms without asking how the chosen channel constrains them. | Lists the access, message and identity needs for any candidate channel, and names the specific facts needed once the channel is chosen. | Meets the three-level bar and also compares candidate channels on effort and risk so the Discovery decision can be made on evidence. |

**Employee identity and access** [MUST] · clause 2.4

Question: The assistant is available to employees, and answers about HR policy may be sensitive. How would you confirm that only the intended employees can reach it on the chosen channel?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention employee identity or access. | Names access control but no way to check it. | Describes how an employee's identity is confirmed on the channel, and how access is tested with an account that should be refused. | Meets the three-level bar and also states how access is reviewed after launch and what happens when an employee leaves. |

**Channel readiness for Pilot** [nice] · clause 2.4

Question: The Pilot with the HR team is part of M3. What would you check on the channel before Pilot to be sure the assistant is available end to end?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does no check before Pilot. | Plans a check but does not cover the full path. | Checks the path from employee to assistant and back on the channel, with a named test account and a pass record. | Meets the three-level bar and also runs a failure drill that shows how an outage on the channel is reported. |

Red flags: Names a specific employee channel or messaging product before the Client has chosen one (open question Q4).; Plans the integration without a way to check employee identity.; Treats the channel as fixed before the channel decision has been recorded.

### ML engineer

**Grounded answers with citations** [MUST] · clause 2.1

Question: Each answer must cite the policy it came from, across the Client's 140 HR policy documents. How would you build and test the answer step so that no answer ships without a citation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes answers without citations, or treats citations as optional. | Proposes citations but no test that checks every answer has one. | Describes an answer step that always returns a citation, and a test that measures citation coverage across the policy set. | Meets the three-level bar and also checks that each citation points to text that supports the answer. |

**Abstain and route to hand-off** [MUST] · clause 2.1

Question: When the assistant is not confident, it must hand off rather than guess. How would you set and measure confidence, and what would you show at M2 that this works?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lets the assistant answer regardless of confidence. | Names a confidence measure but no test of the hand-off. | Defines the confidence measure and threshold, shows low-confidence cases route to hand-off in staging, and measures how often that happens. | Meets the three-level bar and also shows how the threshold was chosen from evaluation results. |

**Answer quality evaluation on the policy set** [nice] · clause 2.1

Question: Before M2, how would you evaluate answer quality across the 140 policy documents, and what results would you need to show that the assistant is answering in staging?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans no evaluation beyond manual spot checks. | Plans an evaluation but names no set of questions or pass criteria. | Names an evaluation set drawn from the 140 documents, pass criteria for correctness and citation, and the results needed for M2. | Meets the three-level bar and also tracks results across policy versions to catch regressions. |

Red flags: Claims a specific language model provider is decided before Discovery (open question Q3).; Accepts answers without citations as acceptable.; Measures quality on a handful of example questions and calls it complete.

### QA engineer

**Pilot test plan with HR sign-off criteria** [MUST] · clause 3

Question: The Pilot with the HR team must end with sign-off (M3). What test plan and sign-off criteria would you propose for the Pilot, and who on the HR team gives the sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes no test plan or sign-off criteria. | Proposes a test plan but no criteria, or criteria with no named signer. | Proposes a test plan with measurable sign-off criteria and names the HR role that signs off M3. | Meets the three-level bar and also agrees the criteria with HR before Pilot starts and records them in the plan. |

**Testing the citation and hand-off rules** [MUST] · clause 3

Question: The assistant must cite a policy for every answer and hand off when it is unsure or when an employee asks for a person. How would you test both rules during Pilot, and what does a failing case look like?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name either rule as something to test. | Names the rules but gives no test cases or failure conditions. | Gives test cases for missing citations and for missed hand-offs, with a stated failure condition for each. | Meets the three-level bar and also tests edge cases such as a request for a person phrased indirectly. |

**Defect triage and re-test loop** [nice] · clause 3

Question: During Pilot the HR team will report answers they believe are wrong. How would you triage those reports and decide which must be fixed before sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans no triage of reported answers. | Triages by severity but not by whether the citation or hand-off rule was broken. | Triages each report by whether it breaks the citation or hand-off rule or is a content issue, and sets which classes block sign-off. | Meets the three-level bar and also re-tests each fix against the original report and records the result. |

Red flags: Proposes sign-off criteria that do not reference the citation rule or the hand-off rule.; Plans Pilot testing without HR team time agreed.; Treats Pilot testing as a substitute for testing in staging before Build completes.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Understands the three phase gates (M1 to M3) and the open decisions that block M1. | Walks the tech lead through the gate list and the open-decision list with no gaps. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Decision log for channel, hosting and model choices, with an owner and a due date for each open item. | Decision log is in the shared project space and every open item has an owner and a due date. | W6 |
| End of week 2 | Fri 12 Mar 2027 | Team sizing confirmed against each role's workstream and phase load. | Signed sizing check, agreed with the Client, covering all eight planned roles. | P1 |
| Day 30 | Tue 30 Mar 2027 | Build progress tracked against M2, with a defined trigger for re-plan. | Status report shows M2 readiness and records the re-plan trigger. | P2 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Lists which SOW decisions are open and what each one blocks. | Written list of open questions Q1 and Q5 with the work each blocks. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Decision criteria for the stack choice agreed with the Client for Discovery. | Decision criteria document accepted by the Client. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Engineering roles and team size confirmed for Build. | Team roster approved against the staffing plan. | P1 |
| Day 30 | Tue 30 Mar 2027 | Build design approved, covering the citation rule and the hand-off rule. | Design review record shows both rules addressed and signed off. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Explains the hand-off requirement in 2.2 and where it sits in the assistant flow. | Describes both triggers and the handover point to the ML engineer without notes. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Hand-off trigger contract agreed with the ML and frontend engineers. | Written trigger contract signed off by both engineers. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Hand-off path built to a staging-ready state. | Staging test shows a hand-off request reaches an HR agent. | P2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off monitoring in place for the Pilot. | Logs record each hand-off with its outcome, and the HR team has reviewed the log. | P3 |

### Data engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Explains the scope of the 140 policy documents and the citation rule in 2.1. | Summarises the citation rule and the document count back to the tech lead. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Inventory of the 140 documents, with a version identifier for each. | Inventory list covers all 140 documents, each with a version. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Load process stores each policy document with its version. | Test load of the full set shows every document stored with its version. | P2 |
| Day 30 | Tue 13 Apr 2027 | Citation traceability shown for staging answers. | Sample of staging answers, each traced to a document and version. | P2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Explains the admin view requirement in 2.3 and the two HR tasks it supports. | Names the two HR tasks and the HR users in own words. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Admin view wireframes agreed with the HR contact. | HR contact signs off the wireframes. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Unanswered-question list and policy version upload built to staging. | Staging demo shows both features working with test data. | P2 |
| Day 30 | Tue 13 Apr 2027 | Usability check with HR users completed. | HR users complete both tasks unaided in a recorded session, with fixes logged. | P2 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Confirms the channel decision recorded at M1 and the access rules that come with it. | Channel decision record is read and acknowledged in writing. | W5 |
| End of week 1 | Fri 19 Mar 2027 | Employee identity and access approach agreed. | Approach note reviewed and accepted by the tech lead. | W5 |
| End of week 2 | Fri 26 Mar 2027 | Assistant reachable on the chosen channel in staging. | Staging test shows an employee test account reaching the assistant and getting a reply. | P2 |
| Day 30 | Tue 13 Apr 2027 | Channel available end to end for the Pilot. | Pilot readiness check passed for the channel, with the result recorded. | P3 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Confirms the language model decision recorded at M1 and its constraints. | Explains the citation rule in 2.1 and the constraints of the recorded model decision without notes. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Citation step built and tested against the policy set. | Test run shows citation coverage measured across the 140 documents. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Low-confidence answers route to hand-off in staging. | Staging test shows low-confidence answers routed to hand-off rather than answered. | W1 |
| Day 30 | Tue 13 Apr 2027 | Answer quality reviewed for M2. | Evaluation report on the policy set shows correctness and citation results. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | States the M3 sign-off condition and who gives it. | Names the M3 condition and the HR role that signs off, in own words. | W7 |
| End of week 1 | Fri 19 Mar 2027 | Pilot test plan drafted. | Test plan covers the citation and hand-off rules and is reviewed with the delivery manager. | W7 |
| End of week 2 | Fri 26 Mar 2027 | Staging test cases for citation and hand-off run before Pilot. | Test run results for citation and hand-off cases are recorded. | P2 |
| Day 30 | Tue 13 Apr 2027 | Pilot sign-off criteria agreed with the HR team. | Written sign-off criteria accepted by the HR team. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 6.5 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
