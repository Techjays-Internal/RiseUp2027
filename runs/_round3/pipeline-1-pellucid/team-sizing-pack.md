# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:41 · model `sonnet`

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
| QA engineer | mid | · | 0.75 | 0.75 | 4.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 3 |
| **Team FTE** | | **1.5** | **5.5** | **5.5** | **36** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Technology stack:** What main programming language and framework will be used for the assistant backend and the admin view? The SOW leaves this to Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Tech lead)
- **Hosting:** Which hosting platform will the assistant run on? The SOW leaves this to Discovery. (blocks: DevOps engineer, Backend engineer)
- **Language model provider:** Which language model provider will be used for the assistant? The SOW leaves this to Discovery. (blocks: ML engineer, Backend engineer)
- **Employee channel:** Which channel will employees use to reach the assistant, and what integration does it need? The Client chooses this during Discovery. (blocks: Integration engineer)
- **HR agent hand-off target:** Which system or tool do HR agents use to receive hand-offs, such as a ticketing tool or the chat channel itself? (blocks: Integration engineer, Backend engineer)

## Workstreams found in the SOW

- **W1 Project management and delivery governance** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.
- **W2 Policy question-answering assistant with citations over 140 HR policy documents** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents
- **W3 Hand-off to an HR agent on low confidence or employee request** (Backend engineer, S, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W4 HR admin view for unanswered questions and policy version upload** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W5 Employee channel integration for the assistant** (Integration engineer, M, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W6 Pilot with the HR team** (QA engineer, S, P3) · clause 3  
  > M3: Pilot with the HR team signed off

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Closing the Discovery decisions that gate the build** [MUST] · clause 4.1

Question: The SOW leaves the main language and framework, the hosting platform, the language model provider, the employee channel and the HR hand-off target to Discovery, and M1 needs channel, hosting and model choice agreed. How would you run the Discovery phase so these are decided and recorded before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes general project kickoff activity and does not name any of the open decisions or tie them to M1. | Names some of the open decisions but gives no owner, no decision forum, and no consequence if a decision is late. | Lists the open decisions, assigns each a client or Orbitline owner, sets a recorded decision point before M1, and says which build roles are blocked until each is closed. | Does everything in three and also proposes a fallback for a decision the client delays, such as starting only the work that does not depend on it, and says how the effect on Build would be shown to the client. |

**Milestone sign-off with the HR team** [MUST] · clause 4.1

Question: M2 is the assistant answering in staging and M3 is the pilot with the HR team signed off. How would you define what the HR team has to see and approve for each milestone, and who signs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the client will sign off when the work is finished and gives no criteria or named approver. | Gives acceptance criteria for one milestone only, or criteria that cannot be checked, such as 'works well'. | Writes checkable acceptance criteria for both M2 and M3, names the HR approver, and says how the evidence is shown (for example a staging demo or pilot results). | Does everything in three and also agrees the criteria with the client before the phase starts, and says what happens to unmet criteria, such as a recorded exception or a re-test. |

**Tracking effort when no budget is stated** [nice] · clause 4.1

Question: The team is planned at 5.5 FTE in Build and Pilot, but the SOW gives no budget figure. How would you track and report effort and progress to the client?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says there is nothing to track against without a budget. | Reports hours spent only, with no comparison to the planned FTE per phase. | Tracks actual effort per role against the planned FTE per phase, reports progress against M1, M2 and M3, and flags the missing budget to the client as an open item. | Does everything in three and also sets a trigger, such as a variance size, that prompts a re-plan conversation and states who decides. |

**Escalating client-owned blockers** [nice] · clause 4.1

Question: The HR hand-off target (ticketing tool or the chat channel itself) is still unanswered when Build is about to start. What do you do, and what do you tell the engineers who depend on it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tells the engineers to guess and carry on, or waits without telling anyone. | Chases the client but does not tell the engineers what they can and cannot start. | Escalates to a named client contact with a date, tells the backend and integration engineers which work can proceed, and logs the risk. | Does everything in three and also brings the cost of delay in lost build time to the client and offers two or three options for the client to pick from. |

Red flags: Treats the open Discovery decisions as technical matters and does not take ownership of closing them.; Cannot say who approves M2 or M3 on the client side.; Names a specific vendor or technology before Discovery has decided.

### Tech lead

**Recording the deferred technology decisions** [MUST] · clause 2.1

Question: The SOW leaves the language and framework, hosting and language model provider to Discovery. How would you evaluate the options and record the decision so the backend, frontend and ML engineers can start Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| States a preferred technology up front without criteria, or says the team will decide as it goes. | Gives some criteria but does not link them to the assistant, the admin view or the hand-off, and does not say how the decision is recorded. | Names criteria drawn from this project (answers cited from 140 policy documents, an HR admin view, hand-off), compares at least two options per decision, and writes down the decision, the reasons and what each role must do next. | Does everything in three and also states what would make the team revisit a choice and how a switch would be limited in cost. |

**Design that joins citations and hand-off** [MUST] · clause 2.2

Question: The assistant must answer from the 140 HR policy documents and hand off to an HR agent when it is not confident or the employee asks for a person. Describe the components and the data that passes between the answering part and the hand-off part.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single component and does not separate answering from hand-off. | Shows both parts but does not say how low confidence is detected or what is passed to the HR agent. | Names the components, says how low confidence and an explicit request for a person each trigger hand-off, and lists what the HR agent receives (question, conversation so far, any cited sources). | Does everything in three and also covers what happens when the hand-off target is unavailable and how the employee is told. |

**Integration across admin view and employee channel** [nice] · clause 2.3

Question: HR uploads new policy versions in the admin view and employees ask questions on the channel chosen in Discovery. How do you keep both consistent so an employee never gets an answer from a superseded policy?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not connect the upload to the answers the assistant gives. | Says answers should use the latest policy but not how a new version reaches the assistant. | Describes the path from upload to the assistant using the new version, says what happens to the old version, and names who checks it. | Does everything in three and also describes how the admin view shows HR which version an answer was based on. |

**Review and readiness for staging** [nice] · clause 3

Question: For M2, the assistant must be answering in staging before the pilot. What do you review and what must be true before you tell the delivery manager the pilot can start?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the code will be reviewed and gives no readiness conditions. | Lists readiness items such as deployment, but none about answer quality or hand-off. | Lists readiness conditions covering cited answers, hand-off working end to end in staging, and the admin view usable by HR, and says who verifies each. | Does everything in three and also says which known defects are acceptable for the pilot and which block it, with reasons. |

Red flags: Chooses a technology before Discovery and does not give reasons tied to this project.; Treats the tech lead role as only writing code, with no decision records or reviews.; Does not see that citations and hand-off need a shared definition of low confidence.

### Backend engineer

**Hand-off triggers** [MUST] · clause 2.2

Question: Hand-off to an HR agent must happen when the assistant is not confident or the employee asks for a person. How would you implement the two triggers and make sure neither is missed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Handles only one of the two triggers, or says hand-off is manual. | Handles both triggers but without a stated rule for what counts as low confidence or a request for a person. | Describes a rule for each trigger, says where the confidence signal comes from, and says how hand-off is tested for each trigger separately. | Does everything in three and also covers an employee who asks for a person mid-conversation and how repeated low-confidence answers are treated. |

**Context passed to the HR agent** [MUST] · clause 2.2

Question: The hand-off target is not yet known (a ticketing tool or the chat channel itself). How would you design the hand-off so the HR agent gets what they need and the work survives a change of target?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits for the target to be known and proposes nothing in the meantime. | Proposes sending the question only, or ties the design to one target. | Defines the content of a hand-off (question, conversation, reason for hand-off) separately from how it is delivered, so the target can be swapped. | Does everything in three and also says how the employee is told the hand-off happened, and how a failed delivery is detected and retried. |

**Failure and duplicate handling** [nice] · clause 2.2

Question: What happens if the hand-off target is down when an employee asks for a person, or the same hand-off is sent twice?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider failures. | Mentions retrying but not what the employee sees or how duplicates are avoided. | Keeps the request until delivered, retries, avoids duplicate hand-offs for the same conversation, and tells the employee a person will follow up. | Does everything in three and also describes how HR would see requests that failed to deliver. |

Red flags: Hard-codes assumptions about the hand-off target before the client has chosen it.; Has no way to tell the employee that hand-off has happened.; Names a specific language, framework or vendor not decided in Discovery as a precondition.

### Frontend engineer

**Unanswered questions view for HR** [MUST] · clause 2.3

Question: HR needs an admin view of unanswered questions. What does an HR person see on that screen, and how do they work through the list?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a plain list of questions with no way to work through it. | Adds one aid such as sorting, but does not say what HR does with each question. | Shows the question, when it was asked and whether it was handed off, lets HR filter or mark items as handled, and says how a new item appears. | Does everything in three and also groups repeated questions so HR can see which policy gaps recur. |

**Policy version upload** [MUST] · clause 2.3

Question: HR uploads new versions of policy documents in the admin view. How does the screen handle a new version of an existing policy, a failed upload and a wrong file?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file picker only and ignores errors and versions. | Handles errors but does not show which version is current. | Shows the current and previous versions of each policy, validates the file before accepting it, shows a clear error on failure, and confirms success to the user. | Does everything in three and also asks for confirmation before replacing a current version and shows when the new version is in use. |

**Usability checked with HR** [nice] · clause 2.3

Question: The pilot is with the HR team. How would you check that the admin view works for HR people who did not help design it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says HR will tell us if something is wrong. | Plans a demo but without tasks or follow-up. | Plans a session where HR staff complete the tasks of reviewing unanswered questions and uploading a policy, notes where they hesitate, and fixes the issues found. | Does everything in three and also sets a pass condition for each task before the pilot. |

Red flags: Designs the admin view for developers rather than HR staff.; Ignores what the user sees when an upload fails.; Names a specific framework as a precondition when the choice is left to Discovery.

### Integration engineer

**Fitting an unknown employee channel** [MUST] · clause 2.4

Question: The assistant will be on the channel the client chooses in Discovery. What would you ask the client and check about a candidate channel before M1 so the integration is feasible?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no questions and waits for the channel to be named. | Asks about access only, such as accounts or permissions. | Asks how employees are identified, how messages are received and sent, what limits the channel has, and who at the client can grant access, and records the answers for the tech lead. | Does everything in three and also compares two candidate channels against the answers and recommends one with reasons. |

**Receiving hand-offs in HR's tool** [MUST] · clause 2.4

Question: HR agents may receive hand-offs through a ticketing tool or in the chat channel itself, and this is unresolved. How would you plan the integration so it works with either?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans for one option only and ignores the other. | Mentions both options but does not say what differs between them. | Names what differs (how a request is created, how the agent replies, how status is seen) and isolates it behind one interface so the choice can change. | Does everything in three and also explains how the employee gets the agent's reply back in the same channel. |

**Reliable message handling** [nice] · clause 2.4

Question: Employees will message the assistant on the channel. How do you handle duplicate, out-of-order or lost messages and a channel outage?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes every message arrives once and in order. | Mentions retries but not duplicates or what the employee sees during an outage. | Handles duplicates, retries failed deliveries, and tells the employee when the assistant is unavailable. | Does everything in three and also says how the team would be alerted and how missed messages would be recovered. |

Red flags: Starts building against an assumed channel before the client has chosen.; Does not ask who at the client can grant channel access.; Names a specific vendor or product before it is decided in Discovery.

### ML engineer

**Answers cited to the 140 policy documents** [MUST] · clause 2.1

Question: The assistant must answer employee questions from the client's 140 HR policy documents with citations. How do you make sure each answer is based on the documents and points to the right one?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Relies on the model's general knowledge and does not link answers to the documents. | Retrieves from the documents but does not check that the cited source supports the answer. | Grounds each answer in retrieved passages, returns the source document and section with it, and checks that the cited passage supports the statement. | Does everything in three and also handles questions that span several policies by citing each one used. |

**Knowing when not to answer** [MUST] · clause 2.1

Question: Hand-off happens when the assistant is not confident. How would you produce a confidence signal for the backend, and what should the assistant do when the documents do not cover the question?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Always produces an answer, even when the documents do not cover the question. | Declines sometimes but has no measured signal to give the backend. | Defines a confidence signal, sets a threshold using test questions, declines with no invented answer when below it, and passes the signal to the backend. | Does everything in three and also measures how often declining happens when it should and when it should not, and tunes the threshold with those numbers. |

**Evaluation set built from the policies** [MUST] · clause 2.1

Question: How would you build a test set of HR questions to decide that the assistant is ready for staging and for the pilot, and to compare model provider options during Discovery?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests by trying a few questions by hand. | Builds a question set but with no expected answers or sources. | Builds questions with expected answers and expected source documents, including questions the policies do not cover, and reports citation and answer correctness separately. | Does everything in three and also gets HR to review the expected answers and reuses the set to compare provider options. |

**Handling new policy versions** [nice] · clause 2.1

Question: HR will upload new versions of policies. How do you make sure the assistant answers from the current version and cites it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider updates. | Says to reload everything when a policy changes, with no check of the result. | Updates only the changed policy, retires the old version from answers, and re-runs the test questions for that policy. | Does everything in three and also tells users when a cited policy changed recently. |

Red flags: Accepts answers without citations or with citations that were not checked.; Has no plan for questions the policies do not cover.; Commits to a model provider before Discovery decides.

### QA engineer

**Pilot test plan for HR sign-off** [MUST] · clause 3

Question: M3 is the pilot with the HR team signed off. How would you plan the pilot so the HR team can decide whether to sign off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to let HR use the assistant and gather opinions at the end. | Plans scenarios but with no pass criteria or way to record results. | Plans scenarios covering answers, citations, hand-off and the admin view, sets pass criteria agreed with HR, and records results and defects during the pilot. | Does everything in three and also sets a daily review of findings with the team and a summary for the sign-off decision. |

**Testing cited answers and hand-off** [MUST] · clause 3

Question: How would you test that the assistant's answers cite the right HR policy and that hand-off to an HR agent happens when the assistant is not confident or when the employee asks for a person?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests that the assistant replies to a message. | Tests answers or hand-off but not both, or checks citations only for existence. | Checks each citation against the policy text, tests questions the policies do not cover for hand-off, tests the explicit request for a person, and checks that the HR agent receives the hand-off. | Does everything in three and also tests wording variations of the same question and flags inconsistent answers. |

**Entry and exit for staging and pilot** [nice] · clause 3

Question: M2 is the assistant answering in staging. What do you need before testing in staging starts, and what defects would stop the pilot from starting?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not distinguish blocking defects from others. | Names blocking defects in general terms such as 'crashes'. | Names entry conditions for staging and blocking defects specific to this project, such as wrong or missing citations or failed hand-off. | Does everything in three and also says who decides to accept a known defect and how it is recorded. |

Red flags: Tests only successful questions and not ones the policies do not cover.; Cannot say who signs off the pilot or on what evidence.; Names a specific test tool or technology that has not been decided.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and the open questions on stack, hosting, model provider, channel and hand-off target, and has a list of owners for each. | A decision tracker exists with each open question, a client or Orbitline owner and a target decision point. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has met the client sponsor and the HR team lead and agreed how decisions are made and recorded. | A written working agreement is shared with the client, naming the approver for M1, M2 and M3. | W1 |
| End of week 2 | Fri 12 Mar 2027 | Discovery decisions on channel, hosting and model choice are ready for client agreement. | A decision summary is sent to the client for M1 with any still-open items marked with an owner. | P1 |
| Day 30 | Tue 30 Mar 2027 | Build is running with a regular status report and acceptance criteria for M2 and M3 agreed. | Status reports show effort per role against plan and progress against M2, and the client has acknowledged the written criteria. | P2 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and the open questions and understands the five unresolved decisions. | A short list of decision options and evaluation criteria per open question is shared with the delivery manager. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has drafted the architecture outline covering the assistant, hand-off and admin view. | A diagram and a one-page note describing components and the data passed between them is reviewed by the delivery manager. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Technology, hosting and model decisions are recorded for M1. | Decision records with reasons are stored where every engineer can read them and the client has agreed them. | P1 |
| Day 30 | Tue 30 Mar 2027 | Engineers are working to the agreed design and reviews are running. | Reviewed changes are merged for each workstream and the staging environment path is agreed for M2. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Understands the hand-off requirement and the decisions recorded in Discovery. | Can explain the two hand-off triggers and the open hand-off target to the tech lead, who confirms. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Has a working development environment and the agreed decision records. | A first change is merged and runs in the shared environment. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Hand-off content and the two triggers are designed with the ML engineer's confidence signal defined. | A written design is reviewed by the tech lead and the ML engineer, with the delivery target left swappable. | W3 |
| Day 30 | Tue 13 Apr 2027 | Hand-off works in the development or staging environment for both triggers. | Test runs show a low-confidence question and an explicit request for a person each producing a hand-off record. | W3 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Understands the admin view requirement and the HR users it serves. | Can describe to the tech lead the two tasks HR must do: review unanswered questions and upload policy versions. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Has a working development environment and a first outline of the admin screens. | Screen outlines for the unanswered questions list and the upload are reviewed by the tech lead. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Outlines have been shown to an HR contact and feedback is captured. | A feedback note from the HR contact lists changes agreed and changes declined with reasons. | W4 |
| Day 30 | Tue 13 Apr 2027 | The admin view can show unanswered questions and accept a policy upload in the development or staging environment. | A demo shows a question appearing in the list and a new policy version uploaded with a visible result. | W4 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Knows the channel and hand-off target decisions made so far and what is still open. | Can state the current status of the channel and hand-off target to the tech lead, who confirms. | W5 |
| End of week 1 | Fri 19 Mar 2027 | Has the access and accounts needed for the chosen channel in a test setting. | A test message from the channel reaches the development environment. | W5 |
| End of week 2 | Fri 26 Mar 2027 | Integration approach is written, with channel specifics separated from hand-off delivery. | A design note is reviewed by the tech lead and the backend engineer. | W5 |
| Day 30 | Tue 13 Apr 2027 | An employee message travels from the channel to the assistant and back in the development or staging environment. | A recorded run shows a question sent on the channel and an answer returned, including a duplicate message handled once. | W5 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has access to the 140 policy documents and understands the citation and confidence requirements. | Can list to the tech lead the document set, the citation need and the open model provider decision. | W2 |
| End of week 1 | Fri 19 Mar 2027 | A first test question set with expected answers and sources exists. | A reviewed file of test questions covers covered and uncovered topics, with expected source documents. | W2 |
| End of week 2 | Fri 26 Mar 2027 | A first end-to-end answer with a citation runs on a subset of policies and the confidence approach is drafted. | A demo shows answers with sources, and a note describes the confidence signal for the backend engineer. | W2 |
| Day 30 | Tue 13 Apr 2027 | The assistant answers from the full policy set with citations in the development or staging environment. | A test run reports citation and answer correctness separately against the test set. | W2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Understands the pilot milestone and the features to be tested. | Can describe to the delivery manager the answers, citations, hand-off and admin view scope of the pilot. | W6 |
| End of week 1 | Fri 19 Mar 2027 | A draft test plan exists with scenarios for answers, citations, hand-off and the admin view. | The plan is reviewed by the tech lead and lists scenarios with expected results. | W6 |
| End of week 2 | Fri 26 Mar 2027 | Pass criteria for the pilot are agreed and a way to record defects is set up. | The HR team lead has acknowledged the criteria and a defect list is open to the whole team. | W6 |
| Day 30 | Tue 13 Apr 2027 | Testing in staging has started against the plan. | A test report lists scenarios run, results and open defects, with any blocking defects marked. | P2 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 4.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
