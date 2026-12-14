# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:24 · model `sonnet`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **36 person-weeks** (the SOW gives no estimate).
- Peak: **5.5 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 0.5 | 0.5 | 0.5 | 4 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.75 | 4.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **1.5** | **5.5** | **5.5** | **36** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Employee channel:** Which channel will the assistant be available on for employees? The Client chooses this during Discovery. (blocks: Integration engineer, Frontend engineer)
- **Hosting:** Where will the assistant be hosted? This is to be decided in Discovery. (blocks: DevOps engineer, Backend engineer)
- **Language model provider:** Which language model provider will be used? This is to be decided in Discovery. (blocks: ML engineer, Backend engineer)
- **Technology stack:** What technology stack will be used for the assistant, hand-off and admin view? This is to be decided in Discovery. (blocks: Tech lead, Backend engineer, Frontend engineer, ML engineer)

## Workstreams found in the SOW

- **W1 HR policy question-answering assistant with citations** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to HR agent on low confidence or employee request** (Backend engineer, S, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee-facing channel integration** (Integration engineer, M, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management and delivery governance** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Closing the open Discovery decisions** [MUST] · clause 4.1

Question: For the Pellucid People Helpdesk Assistant, the employee channel, hosting, language model provider and technology stack are all undecided and must be agreed for milestone M1 by the end of Discovery. How would you run Discovery so that all four decisions are made and recorded before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name all four open decisions, or leaves them to the engineers with no Client owner and no decision point. | Names the four decisions but gives no Client decision owner, no decision-by point inside Discovery, or no record of the outcome. | Names the four decisions, assigns each a Client decision owner and a decision-by point inside Discovery, and says the recorded decisions are the evidence for M1. | Does everything in three, and also says which Build work is held or re-planned if a decision slips and how that impact is raised with the Client. |

**Milestone tracking across the three phases** [MUST] · clause 4.1

Question: Describe how you would track M2 (assistant answering in staging) and M3 (pilot with the HR team signed off) for this project. What would you ask each engineer for each week, and what would make you tell the Client a milestone is at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes general status meetings with no link to M2 or M3 and no at-risk trigger. | Links reporting to M2 or M3 but gives no concrete trigger for at-risk, or no per-person input. | Names the specific evidence for M2 and for M3, the input expected from each workstream owner, and a concrete trigger for flagging risk to the Client. | Does everything in three, and also describes how the HR team's sign-off criteria for M3 are agreed early, not at the end of the pilot. |

**Managing Client dependencies for the HR pilot** [nice] · clause 4.1

Question: The assistant answers from the Client's 140 HR policy documents and HR staff must use the admin view during the pilot. What do you need from the Client's HR team, and by when, to keep the pilot on track?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names no specific need from the HR team. | Names the policy documents or HR availability but not both, and gives no timing relative to the phases. | Names access to the 140 policy documents, named HR people for admin view testing and pilot sign-off, and ties each need to a phase. | Does everything in three, and adds how a late or incomplete document set would be handled and escalated. |

Red flags: Treats the channel, hosting, model provider or stack as already decided when the facts list them as open.; Proposes changing team size, roles or dates on their own instead of raising the change with the Client.; Cannot describe how a milestone would be evidenced.

### Tech lead

**Technology-neutral decision criteria for Discovery** [MUST] · clause 2.1

Question: The technology stack, hosting and language model provider are still to be decided in Discovery. What criteria would you use to recommend each of them for an assistant that answers from 140 HR policy documents with a citation on every answer, and what would you need from the Client to apply them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names preferred products without criteria, or says the decision does not matter. | Gives criteria for some of the three decisions but not all, or does not say what is needed from the Client. | Gives criteria for hosting, model provider and stack that refer to the HR policy content and the citation requirement, and lists the Client inputs needed to apply them. | Does everything in three, and also explains how the choices constrain each other and how the recommendation is written up for M1. |

**Design of the answer, hand-off and admin pieces as one system** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident or the employee asks for a person, and HR can see unanswered questions in an admin view. Walk through how these three parts connect and what information passes between them.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the parts separately and does not say what passes between them. | Links two of the three parts, for example hand-off to unanswered questions, but leaves out one trigger (low confidence or employee request). | Covers both hand-off triggers, says an unanswered or handed-off question is recorded and shown to HR, and names the data passed (question, answer attempt, cited policy or its absence). | Does everything in three, and also names a failure case, such as no agent available or a policy upload changing an earlier answer, and how the design handles it. |

**Review standard and integration of team output** [nice] · clause 2.4

Question: Four engineers will work on the assistant, hand-off, admin view and employee channel in parallel during Build. How would you set the interfaces and review practice so that the assistant is answering in staging for M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no interface agreement or review practice. | Mentions code review or interface agreement but not both, or not tied to M2. | Names the interfaces between the four workstreams, says they are agreed before Build work begins, and describes a review practice that leads to a staging deployment for M2. | Does everything in three, and also says how interface changes are communicated and how integration is tested before the milestone date. |

Red flags: Commits to a specific technology before the Client's Discovery decisions.; Does not mention the citation requirement when discussing answer quality.; Treats hand-off as an afterthought.

### Backend engineer

**Hand-off triggers and routing** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident or when the employee asks for a person. How would you design the two triggers and what happens to the conversation once either fires?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Covers only one of the two triggers, or describes no behaviour after the trigger. | Covers both triggers but does not say how low confidence is decided or what the agent receives. | Covers both triggers, says how the low-confidence threshold is set and reviewed, and states that the agent receives the conversation so far. | Does everything in three, and also covers what the employee is told while waiting and what happens if no agent responds. |

**Working with undecided hosting and model provider** [MUST] · clause 2.2

Question: Hosting and the language model provider are not decided until the end of Discovery. How would you structure the hand-off service so you can start Build as soon as those are chosen and avoid rework if either is changed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says work cannot start, or assumes a choice without saying so. | Suggests separating the provider or hosting dependency but gives no specific boundary. | Names the boundaries where hosting and model provider would be isolated and the interface the hand-off logic relies on, and says which Discovery answers they are waiting for. | Does everything in three, and also says how they would test the hand-off logic without the final provider being available. |

**Recording handed-off and unanswered questions** [nice] · clause 2.2

Question: When the assistant hands off to an HR agent, HR also needs to see unanswered questions. What would the hand-off service record for each handed-off or unanswered question, and how would you expose that record so that other parts of the system, such as the admin view, can read it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Records nothing beyond the question text. | Records the question and outcome but not the reason for hand-off or time. | Records the question, the reason (low confidence or employee request), the time and the outcome, and describes the interface through which the admin view can read this. | Does everything in three, and also covers access control of the records and how the employee's personal details are limited. |

Red flags: Assumes a hosting or model provider choice that has not been made.; Hand-off design has no handling of agent unavailability.; Treats the employee request for a person as optional.

### Frontend engineer

**Admin view for unanswered questions** [MUST] · clause 2.3

Question: HR must be able to see unanswered questions in the admin view. Describe what an HR user sees and does on that screen, from a new unanswered question to its being resolved.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic list with no HR actions. | Describes a list with some detail but no way for HR to see status or what to do next. | Describes a list with question text, time and reason, a status HR can change, and the next action HR takes to resolve the question. | Does everything in three, and also covers filtering or sorting for a large volume and showing repeated questions together. |

**Policy version upload** [MUST] · clause 2.3

Question: HR uploads new versions of the policy documents through the admin view, and the assistant cites policies in its answers. How would you design the upload flow so HR knows which version is live and can correct a wrong upload?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file input only. | Describes upload with confirmation but does not show which version is live or how to correct a mistake. | Shows the live version and previous versions, confirms success or failure of the upload, and provides a way to revert or replace a wrong upload. | Does everything in three, and also says how HR sees whether the new version has been picked up by the assistant. |

**Dependence on the channel and stack decisions** [nice] · clause 2.3

Question: The technology stack and employee channel are decided in Discovery. What can you do for the admin view before those are known, and what must wait?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says nothing can be done, or ignores the open decisions. | Names work that can proceed but not what is blocked. | Names the work that can proceed (screen flows, data needed from the services) and the specific decisions the rest depends on. | Does everything in three, and also proposes how the flows would be validated with HR during Discovery. |

Red flags: Designs the admin view without asking HR what they need to do.; Starts building on an assumed stack before Discovery decisions.; No way to correct a wrong policy upload.

### Integration engineer

**Channel integration once the channel is chosen** [MUST] · clause 2.4

Question: The assistant will be on the employee channel the Client chooses during Discovery. What would you need to learn about the chosen channel to plan the integration, and how would you do so in Discovery?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name specific things to learn about the channel. | Names some things such as access, but not message format limits or how employees are identified. | Names access and permissions, how messages are received and sent, how an employee is identified, and limits on message format, and says how each is confirmed with the Client during Discovery. | Does everything in three, and also names the effect on citations and hand-off, such as how the policy citation is shown in the channel. |

**Carrying citations and hand-off through the channel** [MUST] · clause 2.4

Question: Every answer from the assistant must carry a citation to the HR policy, and the assistant must hand off to an HR agent on request. How would you make sure the employee channel shows the citation and lets an employee reach a person?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions neither citation display nor hand-off in the channel. | Covers one of the two, or covers both without saying what the employee sees. | Describes how the citation is displayed in the channel message and how an employee's request for a person is passed on from the channel, including what the employee sees. | Does everything in three, and also covers how the integration behaves if the channel limits the message format or the channel is unavailable. |

**Staging and pilot readiness of the integration** [nice] · clause 2.4

Question: For M2 the assistant must be answering in staging and for M3 the HR team pilots it. How would you test the channel integration in staging before real employees use it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no staging test approach. | Describes testing messages but not with representative users or access rules. | Describes a staging test with test accounts covering send, receive, identity and failure cases, and a check before the pilot starts. | Does everything in three, and also describes how problems found in the pilot are fed back and fixed. |

Red flags: Assumes a specific channel before the Client decides.; Ignores how citations are shown to employees.; No plan for the channel being unavailable.

### ML engineer

**Answers grounded in the 140 policy documents with citations** [MUST] · clause 2.1

Question: The assistant must answer using the Client's 140 HR policy documents and cite the policy for every answer. How would you make sure an answer only draws on those documents and that its citation points to the right policy?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not explain how answers are limited to the documents or how the citation is produced. | Explains grounding in the documents but not how the citation is checked for correctness. | Explains how answers are restricted to the 140 documents, how the cited policy is derived from the content used, and how a wrong or missing citation is detected. | Does everything in three, and also says what the assistant does when no policy covers the question. |

**Evaluating answer quality and confidence** [MUST] · clause 2.1

Question: How would you test whether the assistant's answers are correct and cited properly before the HR pilot, and how would you produce a confidence signal that can be used to decide when the assistant should not answer on its own?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes only informal checking with no test set. | Proposes a test set but with no measure of citation correctness or no confidence signal. | Proposes a set of questions with expected answers and policies drawn from the documents, measures answer and citation correctness, and defines a confidence signal with a stated threshold. | Does everything in three, and also uses HR staff to review results and describes how the threshold is adjusted from pilot results. |

**Handling the undecided model provider and policy updates** [nice] · clause 2.1

Question: The language model provider is decided at the end of Discovery, and HR will upload new policy versions. How would you build the answering so a provider change or a new policy version does not mean starting again?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not address either change. | Addresses one of the two changes. | Describes keeping the provider behind a boundary, re-running the same test set after a change, and how a new policy version replaces the old one in the answers and citations. | Does everything in three, and also says how answers given from an older policy version are identified. |

Red flags: Assumes a language model provider before the Client decides.; Accepts answers with no citation or an unchecked citation.; Has no way to measure answer correctness before the pilot.

### QA engineer

**Test plan for cited answers** [MUST] · clause 2.1

Question: Every answer from the assistant must cite an HR policy from the Client's 140 documents. How would you test this before M2, and what would count as a failed answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes general testing with no check on citations or the policy documents. | Checks that a citation is present but not that it points to the correct policy, or defines no failure rule. | Builds test questions from the 140 documents, checks both that a citation is present and that it matches the policy that answers the question, and lists failure cases such as missing, wrong or uncited answers. | Does everything in three, and also includes questions that no policy covers and checks the assistant does not give a cited-looking answer. |

**Testing hand-off and the admin view** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent on low confidence or when the employee asks for a person, and HR sees unanswered questions and uploads policy versions in the admin view. Describe the test cases you would write for these before the pilot.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only the happy path of one feature. | Covers both hand-off triggers or the admin view, but not both areas. | Has cases for both hand-off triggers, for an unanswered question appearing in the admin view, and for a policy upload and a wrong upload being corrected, each with an expected result. | Does everything in three, and also covers no agent available and a new policy version changing the answer to an earlier question. |

**Staging acceptance and pilot defect handling** [nice] · clause 2.4

Question: The channel, hosting and model provider are undecided until the end of Discovery. How would you prepare QA during Discovery, and how would you run defects found in staging and in the HR pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits until Build with no preparation, or has no defect process. | Prepares something during Discovery but does not say how defects are recorded or prioritised. | Prepares test data and cases that do not depend on the channel or provider, and describes recording defects with severity and a rule for what blocks M2 and M3. | Does everything in three, and also describes agreeing pilot acceptance criteria with the HR team before the pilot starts. |

Red flags: Accepts an answer as correct without checking the cited policy.; Plans tests around a specific channel or provider that has not been chosen.; Has no rule for which defects block a milestone.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Read the SOW and the four open questions (channel, hosting, language model provider, technology stack) and set up the Client contact list with a decision owner for each. | A decision log exists with the four open questions, each with a named Client owner. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Agree the Discovery plan and reporting routine with the Client, including how M1 will be evidenced. | Discovery plan and reporting routine are confirmed in writing by the Client. | W5 |
| End of week 2 | Fri 12 Mar 2027 | Get the four Discovery decisions recorded and confirm the Build team's start with the Client. | Decision log shows all four decisions recorded and M1 evidence is ready for Client sign-off. | P1 |
| Day 30 | Tue 30 Mar 2027 | Run the milestone tracking for M2 with per-workstream input and agree the HR pilot sign-off criteria for M3. | A tracking report covers all four workstreams against M2, and the M3 sign-off criteria are written and shared with the HR team. | W5 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Read the SOW and the open questions and list the decision criteria for hosting, language model provider and stack. | A criteria list is shared with the delivery manager and mapped to each open question. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Gather the Client inputs needed to apply the criteria, including access to the 140 policy documents. | A list of received and outstanding Client inputs exists, and the policy documents are accessible to the team. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Write up the recommendation for hosting, model provider and stack, and the interfaces between assistant, hand-off, admin view and channel. | A recommendation note and an interface outline are reviewed with the Client and the delivery manager for M1. | P1 |
| Day 30 | Tue 30 Mar 2027 | Have the review practice running for all four engineers and the integrated build on its way to staging. | Reviewed changes from all four workstreams are merged and an integration check has run. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the SOW clause on hand-off and the recorded Discovery decisions on hosting and model provider. | Written summary of the hand-off requirement and the decisions that affect it, confirmed by the tech lead. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Have a working development environment and a first outline of both hand-off triggers and the record kept per handed-off question. | A design note covering both triggers and the recorded fields is reviewed by the tech lead. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Have the hand-off service running with the provider and hosting behind a boundary and testable without the final provider. | Tests for both triggers pass and the service runs in the development environment. | W2 |
| Day 30 | Tue 13 Apr 2027 | Have hand-off working in staging and readable by the admin view. | A demo in staging shows a low-confidence hand-off and an employee request for a person, both recorded. | P2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the SOW clause on the admin view and the recorded decisions on the channel and stack. | Written summary of the admin view scope and the decisions it depends on, confirmed by the tech lead. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Agree the admin view screen flows with an HR contact for unanswered questions and policy upload. | Screen flows are signed off by a named HR contact. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Have the unanswered questions list working against the data from the hand-off service. | The list shows question, time, reason and status from real test data in the development environment. | W3 |
| Day 30 | Tue 13 Apr 2027 | Have the policy upload flow with live version display and correction working in staging. | A demo in staging shows an upload, the live version shown, and a wrong upload corrected. | W3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the SOW clause on the employee channel and the recorded channel decision. | A short note lists what is known and unknown about the chosen channel, confirmed by the tech lead. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Confirm with the Client access, permissions, message format limits and how employees are identified on the channel. | A channel requirements note lists each item as confirmed by the Client contact. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Have a test account sending and receiving messages through the channel in the development environment. | A test conversation is logged in both directions, including how a citation is shown. | W4 |
| Day 30 | Tue 13 Apr 2027 | Have the channel integration working in staging with citation display and the route to a person. | A staging demo shows a cited answer and an employee request for a person reaching the hand-off service. | P2 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the SOW clause on the assistant and gain access to the 140 HR policy documents. | All 140 documents are accessible to the ml engineer and the document list is checked against the Client's list. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Build a first test set of questions with expected answers and cited policies from the documents. | The test set is shared with the tech lead and an HR contact for review. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Have the assistant answering from the documents with a citation and a confidence signal, with the provider behind a boundary. | A run of the test set reports answer correctness and citation correctness. | W1 |
| Day 30 | Tue 13 Apr 2027 | Have the assistant answering in staging with the confidence threshold agreed with the backend engineer. | A staging demo shows cited answers, a no-policy-covers case and a low-confidence case, with the test set results attached. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the SOW, milestones and open questions and list what can be tested regardless of the channel and provider choices. | A short test scope note is shared with the tech lead and delivery manager. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Write test cases for cited answers, both hand-off triggers, the unanswered questions list and policy upload. | A test case list with expected results is reviewed by the tech lead. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Set up the defect process with severity levels and the rule for what blocks M2 and M3. | The defect process is agreed by the delivery manager and the first test run is recorded in it. | P2 |
| Day 30 | Tue 13 Apr 2027 | Run the staging acceptance tests for M2 and agree pilot acceptance criteria with the HR team. | A staging test report is issued and the pilot acceptance criteria are confirmed by an HR contact. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 4.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
