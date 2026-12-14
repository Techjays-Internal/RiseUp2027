# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:33 · model `sonnet`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **27 person-weeks** (the SOW gives no estimate).
- Peak: **4.5 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 0.5 | 0.5 | 0.5 | 4 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 0.25 | · | 1 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | · | 4 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.5 | 0.25 | 2.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **1.5** | **4.5** | **3** | **27** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Main language/framework:** Which main programming language and framework will be used to build the assistant and admin view? (blocks: Backend engineer, Frontend engineer, ML engineer, Integration engineer)
- **Hosting platform:** Which hosting platform will the assistant be deployed on? (blocks: Backend engineer, DevOps engineer, ML engineer)
- **Language model provider:** Which language model provider will power the assistant? (blocks: ML engineer, Backend engineer)
- **Employee channel:** Which channel will the Client choose for employees to reach the assistant? (blocks: Integration engineer, Frontend engineer)

## Workstreams found in the SOW

- **W1 HR policy question-answering assistant with citations** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to an HR agent** (Backend engineer, S, P2) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel delivery** (Integration engineer, S, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Closing open decisions before M1** [MUST] · clause 4.1

Question: The Pellucid helpdesk assistant has four unanswered decisions: main language/framework, hosting platform, language model provider and employee channel. Discovery ends with M1, 'Channel, hosting and model choice agreed'. How would you get each one decided in the Discovery phase, and what do you do if the Client has not decided by the end of it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name the four decisions, or says only that they will 'follow up' with no owner or date. | Names the four decisions and an owner for some of them, but gives no order, deadline or fallback if the Client does not decide. | Names all four decisions, assigns each a Client decision-maker, sets a deadline before the M1 date, and says unresolved items are escalated and shown to the Client as blockers for the Build phase. | Does everything in three, and also says which roles are blocked by each undecided item, proposes options for the Client to choose from, and states what Build work can safely start while a decision is pending. |

**Milestone tracking across Discovery, Build and Pilot** [MUST] · clause 4.1

Question: Pellucid has three milestones: M1 (choices agreed), M2 (assistant answering in staging) and M3 (pilot with the HR team signed off). How would you track and report progress against them, and what would make you flag M2 as at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes general status meetings and does not link reporting to M1, M2 or M3. | Links reporting to the milestones but names no measurable completion criteria or risk triggers. | Gives a completion criterion for each of M1, M2 and M3, names at least two specific risk triggers for M2 (for example an unresolved Q1-Q3 decision or the assistant not yet producing cited answers), and says how often and to whom the Client is told. | Does everything in three, and also describes how a slipped dependency is traced to the affected workstream and role, and what scope or sequencing options are put to the Client rather than silently absorbing the delay. |

**Securing HR sign-off for the pilot** [nice] · clause 4.1

Question: M3 requires the HR team to sign off the pilot. How would you agree with HR what 'signed off' means, and how would you collect their feedback during the Pilot phase?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says HR will 'approve when happy' and gives no criteria or feedback method. | Mentions agreeing criteria with HR but names no examples, and feedback collection is informal. | Names who in HR signs off, agrees written criteria before the Pilot phase starts (for example answers cited to policy and hand-offs reaching an HR agent), and sets a recurring feedback review with a record of issues raised and closed. | Does everything in three, and also separates blocking issues from accepted known issues, gets that list agreed with HR in writing, and says what evidence is shown at sign-off. |

Red flags: Treats the open decisions (language/framework, hosting, model provider, channel) as engineering details to settle later rather than Client decisions needed for M1.; Cannot say which roles are blocked by which open decision.; Proposes to change role numbers, loading or dates in the staffing plan instead of raising a change request.

### Tech lead

**Technology-neutral architecture and decision record** [MUST] · clause 2.1

Question: The main language/framework, hosting platform and language model provider for the Pellucid assistant are not yet chosen. How would you structure the architecture and the decision record in Discovery so that the choices can be agreed for M1 without rework in Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a preferred technology or says the team will 'decide as we go', with no decision criteria. | Lists the three decisions and some criteria, but does not say how components stay independent of the choice or how the decision is recorded. | Lists the three open decisions, gives at least three criteria for each (for example the 140-document policy corpus, a citation for every answer, hand-off to an HR agent), describes the interfaces between components that stay stable whichever option is chosen, and says the decision is written down and agreed with the Client before M1. | Does everything in three, and also names the consequences of each option on specific workstreams (W1 to W4) and what each decision costs to reverse after Build starts. |

**Guaranteeing a citation on every answer** [MUST] · clause 2.1

Question: The SOW requires 'a citation to the policy for every answer' across 140 HR policy documents. How would you design and review the assistant so that no answer reaches an employee without a citation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the assistant 'will include sources' without describing how this is enforced. | Describes adding a citation to answers but does not say what happens when no policy supports an answer. | States that an answer without a supporting policy passage is not shown as an answer and goes to the hand-off path instead, says each citation identifies the policy document and version, and names a review check that samples answers for citation correctness. | Does everything in three, and also describes how citations are kept correct when HR uploads a new policy version and how citation failures are measured and reported. |

**Cross-component integration of assistant, hand-off, admin view and channel** [nice] · clause 2.2

Question: Hand-off to an HR agent, the HR admin view and the employee channel all depend on the assistant's confidence and unanswered questions. How would you define the contracts between these parts so that M2, the assistant answering in staging, can be reached by the end of Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the parts separately and does not say how they exchange information. | Names some data passed between parts (for example the question and the answer) but leaves out confidence, unanswered status or the policy citation. | Defines what is passed from the assistant to the hand-off, to the admin view and to the channel, including the question, confidence outcome and citations, and says the contracts are agreed before the engineers build against them. | Does everything in three, and also says how contract changes are versioned and reviewed, and how a staging test shows all four parts working together for M2. |

Red flags: Recommends a specific language, framework, hosting platform, model provider or channel before the Client has decided.; Accepts answers without citations as 'good enough' for the pilot.; Does not review other engineers' work or says reviews are optional.

### Backend engineer

**Hand-off trigger rules** [MUST] · clause 2.2

Question: The SOW says the assistant hands off to an HR agent 'when the assistant is not confident or the employee asks for a person'. How would you implement these two triggers, and how would you decide what 'not confident' means?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes only the 'asks for a person' trigger or a generic escalation, and does not define 'not confident'. | Describes both triggers but sets 'not confident' by a guess, with no way to test or adjust it. | Describes both triggers, states that 'not confident' is a measurable condition agreed with the ML engineer (for example no supporting policy passage or a score below an agreed threshold), and says it is tested with example questions that should and should not hand off. | Does everything in three, and also covers what happens if the hand-off cannot reach an agent, and how the threshold is reviewed using real unanswered questions from the pilot. |

**Context passed to the HR agent** [MUST] · clause 2.2

Question: When a Pellucid employee is handed to an HR agent, what information should the agent receive so the employee does not have to repeat themselves, and how would you handle personal information in that hand-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the agent receives the 'conversation' with no detail. | Names the question and the reason for hand-off but not the assistant's attempted answer or how personal data is handled. | Names the employee's question, the conversation so far, the reason for the hand-off and any policy the assistant found, and says who may see this data and that only necessary data is passed. | Does everything in three, and also says how the hand-off is recorded so HR can see it in the admin view as an unanswered question, and how a failed hand-off is retried and reported. |

**Working with undecided hosting and model provider** [nice] · clause 2.2

Question: Hosting platform and language model provider are not decided yet. How would you design the hand-off service so it does not depend on either choice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says work cannot start until the decisions are made. | Says the service will be 'flexible' without naming an interface or a boundary. | Names a boundary (for example an input and output contract with the assistant) that keeps the hand-off logic separate from hosting and provider, and lists what will be confirmed once the choices are made. | Does everything in three, and also lists what to test again after the decisions and the effort expected for that retest. |

Red flags: Defines the 'not confident' threshold alone without involving the ML engineer.; Assumes the hosting platform, language or model provider without confirmation from the Client.; Passes more employee personal data to the hand-off than needed.

### Frontend engineer

**Unanswered questions view for HR** [MUST] · clause 2.3

Question: HR needs an admin view of unanswered questions for the Pellucid assistant. What would you show for each question, and how would HR use the list to improve the policy content?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it shows a list of questions with no detail on content or HR's use of it. | Names some fields (for example question text and date) but nothing on status, grouping or action. | Names the fields shown (question, time, reason it was unanswered, whether it was handed off), a way for HR to mark a question as handled, and filtering so that HR can find repeated questions that point to a missing policy. | Does everything in three, and also describes how large volumes are handled (sorting, paging, grouping similar questions) and checks this with HR users before M2. |

**Policy version upload** [MUST] · clause 2.3

Question: HR must be able to upload new versions of policy documents. How would the admin view guide an HR user through an upload, and what would it show when the upload fails or the file is unsuitable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file selector only. | Describes upload and a success message but not version information or error handling. | Describes selecting which policy is being replaced, showing the current and new version, confirming before publish, and clear error messages for an unsuitable file, with the user not losing their input on failure. | Does everything in three, and also covers showing when the new version is in effect for the assistant's answers, and how an HR user can see or reverse the last change. |

**Access and usability for the HR team** [nice] · clause 2.3

Question: The admin view will be used by non-technical HR staff and handles policy documents. How would you limit who can use it and how would you test it with HR before M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not mention access limits or testing with users. | Mentions login but not who is allowed or how it is tested. | Says that only named HR staff can open the view, describes a walkthrough with at least one HR user on the upload and unanswered question tasks, and says the findings are fixed or logged before M2. | Does everything in three, and also sets task completion measures for the walkthrough and describes how permissions will be reviewed during the pilot. |

Red flags: Designs the admin view without speaking to an HR user.; Assumes a front-end language or framework before the Client has decided.; Treats policy upload as a plain file save with no versioning.

### Integration engineer

**Channel-independent delivery until the channel is chosen** [MUST] · clause 2.4

Question: The employee channel is chosen by the Client during discovery and is not yet known. How would you structure the assistant's delivery so that the choice made at M1 changes as little as possible in Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits for the choice or names a channel without Client confirmation. | Says the integration will be 'modular' without saying what stays common and what is channel-specific. | Separates a common message contract (employee question, answer with citation, hand-off notice) from the channel-specific connection, lists the questions to put to the Client about the channel (for example employee sign-in, message limits, how links are shown), and plans the connection work after M1. | Does everything in three, and also describes a way to test the common contract with a stand-in channel in staging so M2 is not blocked by channel access. |

**Presenting citations and hand-off to employees** [MUST] · clause 2.4

Question: Every answer must carry a policy citation, and some conversations go to an HR agent. How would you make sure both reach the employee correctly through whichever channel is chosen?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the channel will 'show the answer' with no mention of citation or hand-off. | Mentions showing citations but not what to do when the channel cannot show them as intended, or not the hand-off message. | Describes how the citation is shown in the channel, what the employee sees when handed off to an HR agent, and what happens when the channel limits message size or formatting. | Does everything in three, and also describes testing with real HR policy questions in the channel and how delivery failures are detected and reported. |

**Rollout support during the pilot** [nice] · clause 2.4

Question: In the Pilot phase the HR team uses the assistant through the chosen channel. How would you prepare the channel for the pilot and deal with problems found?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe preparation beyond 'turning it on'. | Describes a checklist but not monitoring or how issues are handled. | Describes a readiness check before the pilot starts, a way to see delivery errors during it, and a named route to report and fix channel issues. | Does everything in three, and also describes a rollback or pause step for the channel and how pilot users are told. |

Red flags: Assumes a channel before the Client has chosen it.; Ignores that the channel may limit how citations and links are shown.; Does not plan to test the channel with the HR team's real questions.

### ML engineer

**Grounding answers in the 140 HR policy documents** [MUST] · clause 2.1

Question: The assistant must answer employee questions using Pellucid's 140 HR policy documents. How would you make sure each answer is supported by those documents and not by anything else?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will 'use the documents' without describing how answers are tied to them. | Describes retrieving policy content for a question but not how unsupported answers are prevented. | Describes preparing the 140 documents so passages can be found, restricting answers to the retrieved policy passages, and refusing or handing off when no passage supports an answer, with the method written in provider-neutral terms. | Does everything in three, and also covers documents that conflict or overlap, old versions of a policy, and how answers are checked against the source text. |

**Citation for every answer** [MUST] · clause 2.1

Question: The SOW requires a citation to the policy for every answer. How would you produce citations and how would you test that they are correct?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will add the source name. | Describes attaching the source of the retrieved passage but does not describe checking that the answer is supported by that source. | Describes citing the specific policy document (and version) the answer is drawn from, a check that the cited passage supports the claim, and a test set of example questions with expected policies that is run before M2. | Does everything in three, and also reports citation accuracy on the test set, keeps the set up to date when policies change, and describes how failures are reviewed with HR. |

**Low-confidence behaviour feeding hand-off** [MUST] · clause 2.1

Question: The assistant hands off to an HR agent when it is not confident. How would you determine when the assistant is not confident and agree that with the backend engineer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not define low confidence or relies on the model's own statement without checking. | Proposes a threshold with no data to support it. | Defines a measurable low-confidence condition, tests it on example questions answerable and not answerable from the 140 documents, and shares the result and the agreed condition with the backend engineer. | Does everything in three, and also sets out how the condition is tuned using unanswered questions in the pilot and the trade-off between wrong answers and extra hand-offs. |

**Provider and hosting choices that are still open** [nice] · clause 2.1

Question: The language model provider and hosting platform are not yet chosen. What would you want to know from the Client before M1, and how would you compare options?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a provider or platform as the answer. | Lists general factors such as cost and quality without relating them to this project. | Lists project-specific factors (for example HR policy data sensitivity, answering from 140 documents with a citation, hand-off needs) and a small test using the same sample questions on each option. | Does everything in three, and also states what would make an option unacceptable and how a later change of provider would be limited in effort. |

Red flags: Allows answers with no supporting policy passage to be shown as confident answers.; Names a model provider or tool that has not been chosen by the Client.; Has no way to measure answer or citation quality before staging.

### QA engineer

**Test set for cited answers** [MUST] · clause 2.1

Question: The Pellucid assistant must answer from 140 HR policy documents with a citation for every answer. How would you build a test set to check this before M2, and what result would stop a release to staging?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the assistant will be 'tested with some questions' and gives no pass or fail rule. | Describes a set of questions but does not say how citations are checked or what result blocks release. | Describes a set covering questions answerable from the policies, questions not covered by any policy and questions across more than one policy, checks that each answer has a citation to the right policy document, and states a pass rule agreed with the tech lead that blocks release when any answer lacks a citation. | Does everything in three, and also says how the set is refreshed when HR uploads a new policy version and how results are tracked from one build to the next. |

**Testing hand-off triggers** [MUST] · clause 2.2

Question: The assistant hands off to an HR agent when it is not confident or the employee asks for a person. How would you test both triggers and the hand-off itself?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only that a hand-off can happen once. | Tests both triggers but does not check what the HR agent receives or what happens when no agent is reachable. | Writes cases for both triggers, including questions just inside and just outside the agreed confidence condition, checks that the HR agent receives the question and reason, and checks what the employee sees. | Does everything in three, and also tests a hand-off that fails to reach an agent and checks the event shows up as an unanswered question for HR. |

**Acceptance testing of admin view and channel** [nice] · clause 2.3

Question: The HR admin view and the employee channel must both work in staging for M2. How would you plan acceptance tests for the policy upload, the unanswered questions list and delivery through the channel when the channel is not yet known?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate the admin view from the channel or waits for the channel to be chosen before planning. | Lists tests for the admin view but not for the channel, or does not say how channel tests are prepared before the choice. | Writes tests for uploading a new policy version, showing an unanswered question and delivering a cited answer, keeps channel tests expressed as what the employee sees so they apply to any channel, and adds channel-specific checks after M1. | Does everything in three, and also covers invalid files and the effect of a new version on answers, and runs the checks again after each fix. |

**Defect handling during the pilot** [nice] · clause 2.1

Question: During the Pilot phase the HR team reports problems with answers. How would you record, rank and retest these so M3 sign-off is based on evidence?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says problems will be 'passed to the developers'. | Records problems but has no ranking or retest step. | Records each problem with the question, the answer given and the expected policy, ranks them with the delivery manager as blocking or not blocking for M3, and retests each fix before closing it. | Does everything in three, and also adds each confirmed problem to the test set and reports counts opened and closed to the delivery manager before sign-off. |

Red flags: Accepts an answer with no citation as a pass.; Plans tests around a specific technology or channel that the Client has not chosen.; Reports a defect as closed without retesting it.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and the staffing plan, and has a list of the four open decisions (language/framework, hosting, model provider, channel) with a Client contact for each. | Decision log exists with four entries, each with an owner and a due date before M1. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has agreed a reporting routine with the Client covering M1, M2 and M3 and has met each team lead. | Written reporting routine shared with the Client and a milestone plan showing completion criteria for M1, M2 and M3. | W5 |
| End of week 2 | Fri 12 Mar 2027 | Has chased the open decisions and shown the Client which roles are blocked by each one. | Decision log updated with status, blocked roles and any escalations; Client has a written summary before M1. | P1 |
| Day 30 | Tue 30 Mar 2027 | Is running the delivery rhythm for Build, with risks for M2 tracked and the pilot sign-off criteria drafted with HR. | Risk log with owners, a milestone report sent to the Client, and a draft sign-off criteria document for M3. | W5 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and the four open decisions and can explain how each one affects the design. | A one-page note listing each open decision, the workstreams it affects and the criteria to choose by. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has a draft of the decision record covering language/framework, hosting and model provider, with options and criteria. | Draft decision record shared with the delivery manager and reviewed in a call. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Has agreed the choices with the Client, and has defined the contracts between assistant, hand-off, admin view and channel. | Signed-off decision record for M1 and a written contract document reviewed by the engineers starting Build. | P1 |
| Day 30 | Tue 30 Mar 2027 | Is running code review and technical guidance for Build, and the citation rule for every answer is enforced in the design. | Review records for each workstream and a staging test result showing answers carrying citations or going to hand-off. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has read the SOW clause on hand-off and the decision record, and knows which choices are still open. | Short note listing the two hand-off triggers and the decisions that could affect them. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has agreed with the ML engineer how 'not confident' will be measured and has a first design for what the HR agent receives. | Written trigger definition signed by both engineers and a draft hand-off data list reviewed by the tech lead. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Has a working hand-off for both triggers in the test environment, kept separate from the open hosting and provider choices. | Demo of an employee asking for a person and of a low-confidence question both reaching an HR agent route. | W2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off has passed QA cases, including a failed hand-off, and is ready for the pilot. | QA test results with no open blocking defects for hand-off and a note on retest effort after any late decision. | W2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has read the SOW clause on the admin view and the decision record, and knows which choices are still open. | Short note on the two admin tasks (unanswered questions, policy upload) and the decisions that could affect them. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has agreed the admin view screens and fields with an HR user. | Screen sketches for the unanswered questions list and the upload flow, with notes from the HR review. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Has a first working version of the unanswered questions list and the upload flow in the test environment. | Demo to the tech lead showing a question listed, marked as handled, and a policy version uploaded with an error case. | W3 |
| Day 30 | Tue 13 Apr 2027 | Admin view has been walked through by HR users and findings are fixed or logged. | Walkthrough record with at least one HR user and QA results with no open blocking defects for the admin view. | W3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has read the SOW clause on channel delivery and the decision record, and knows whether the channel has been chosen. | Short note listing channel questions to put to the Client and the common message contract draft. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has agreed the common message contract (question, cited answer, hand-off notice) with the tech lead and has a stand-in channel for testing. | Contract document reviewed by the tech lead and a stand-in channel running in the test environment. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Has started the channel-specific connection based on the chosen channel, showing citations and the hand-off message. | Demo of a cited answer and a hand-off notice appearing the way an employee would see them. | W4 |
| Day 30 | Tue 13 Apr 2027 | Channel is ready for the pilot, with a readiness check done and a route for reporting delivery issues. | Completed readiness checklist, QA results with no open blocking channel defects and a named issue contact for HR. | W4 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has read the SOW clause on the assistant and has access to the 140 HR policy documents. | Inventory of the 140 documents with versions and any that overlap or conflict. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has a method for answering only from policy passages, with a citation for each answer, written in terms that do not depend on the provider. | Method note reviewed by the tech lead, and a first set of example questions with expected policies. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Has an assistant answering sample questions with citations, and has agreed the low-confidence condition with the backend engineer. | Demo on the example questions with citations shown, and a signed condition shared with the backend engineer and QA. | W1 |
| Day 30 | Tue 13 Apr 2027 | Assistant is answering in staging, with citation accuracy measured on the QA test set. | Citation accuracy results from the test set, with failures reviewed and a fix plan for each. | W1 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has read the SOW, the milestones and the decision record, and knows which choices are still open. | Short note listing what will be tested for M2 and which tests depend on open decisions. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has a draft test plan and a first test set for cited answers and hand-off triggers, agreed with the tech lead. | Test plan and test set reviewed by the tech lead, with a stated pass rule that blocks release when an answer has no citation. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Has run the first tests against the assistant and the hand-off in the test environment and logged defects. | Test run report listing cases passed and failed, with each defect assigned to an engineer. | P2 |
| Day 30 | Tue 13 Apr 2027 | Is ready to support the pilot, with defect ranking agreed with the delivery manager and test set updated. | Defect ranking rules shared with the delivery manager, retest records for closed defects and an updated test set. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 3.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
