# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:40 · model `sonnet`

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
| Backend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.75 | 4.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **1.5** | **5.5** | **5.5** | **36** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Language model provider:** Which language model provider will be used for the assistant? The SOW leaves it to Discovery. (blocks: ML engineer, Backend engineer)
- **Hosting platform:** Which hosting platform will the assistant and admin view run on? The SOW leaves it to Discovery. (blocks: DevOps engineer, Backend engineer, Tech lead)
- **Main language and framework:** What is the technology stack (main programming language and framework) for the backend and the admin view? The SOW leaves it to Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Tech lead)
- **Employee channel:** Which channel will employees use to reach the assistant (for example chat tool, intranet or email)? The Client chooses it during Discovery. (blocks: Integration engineer, Frontend engineer)

## Workstreams found in the SOW

- **W1 HR policy question-answering assistant with citations** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents
- **W2 Hand-off to an HR agent on low confidence or employee request** (Backend engineer, M, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel integration for the assistant** (Integration engineer, S, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management and delivery governance** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone governance across Discovery, Build and Pilot** [MUST] · clause 4.1

Question: The Pellucid helpdesk assistant has three milestones: M1 channel, hosting and model choice agreed; M2 assistant answering in staging; M3 pilot with the HR team signed off. Walk us through how you would track and report progress against these three, and what you would do if M1 slipped.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes generic status reporting and does not name the three milestones or link them to each other. | Names the milestones and a reporting rhythm but does not say how a slip in M1 affects M2 or M3. | Names M1, M2 and M3, defines a done check for each, and states that a late M1 delays the Build start because the build engineers are blocked on the open decisions. | Does everything in three and also proposes a concrete recovery option for a late M1, such as a decision deadline agreed with the Client or a reduced-scope M2, with the trade-off stated. |

**Closing open decisions that block the team** [MUST] · clause 4.1

Question: The language model provider, hosting platform, main language and framework, and employee channel are all left to Discovery. How would you run Discovery so each is decided and recorded before the engineers start?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not identify the open decisions or assumes the team can pick them later without the Client. | Lists some of the open decisions but gives no owner, date or record of the decision. | Lists all four decisions, assigns an owner and a decision-needed-by point for each, and records each answer in a shared place the team can see. | Does everything in three and also maps each decision to the roles it blocks and sequences the Client conversations so the longest-blocking decisions are asked first. |

**Client sign-off and pilot readiness with HR** [nice] · clause 4.1

Question: M3 needs sign-off from the HR team after the pilot. How do you agree with HR what signed off means before the pilot starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says sign-off will be requested at the end without agreeing criteria earlier. | Mentions agreeing criteria but leaves them vague, such as the HR team is happy. | Agrees written criteria with the HR team before the pilot starts, names who signs, and schedules a review at the end of the pilot. | Does everything in three and also defines how unanswered questions and hand-offs seen in the pilot are counted and reported to HR as evidence for sign-off. |

Red flags: Treats the model, hosting, stack and channel as already decided although the facts leave them to Discovery.; Cannot name the three milestones or who signs M3.; Plans to resolve scope or decision conflicts by changing team size or dates without raising it with the Client.

### Tech lead

**Discovery decision records for model, hosting and stack** [MUST] · clause 2.1

Question: Discovery must end with the language model provider, hosting platform, main language and framework, and employee channel agreed for the Pellucid assistant (M1). How would you compare the options and record the decision, given that the assistant answers from 140 HR policy documents?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a preferred option for each without criteria or says the choice does not matter. | Gives criteria for some decisions but does not tie them to the HR policy question-answering, hand-off, admin view or channel work. | States criteria for each decision tied to this project's needs, such as citation of policy documents and hand-off to an HR agent, and writes a decision record that the engineers can follow. | Does everything in three and also names the risk of each choice, a fallback, and which workstreams must be re-planned if the Client picks differently. |

**Joining the assistant, hand-off, admin view and channel into one design** [MUST] · clause 2.2

Question: Describe the interfaces between the question-answering assistant, the hand-off to an HR agent, the admin view for unanswered questions and policy uploads, and the employee channel. What data crosses each boundary?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the components separately and does not say what passes between them. | Names some boundaries but omits one, such as how the confidence outcome reaches the hand-off or how unanswered questions reach the admin view. | Names all four boundaries and states what crosses each, including the confidence outcome to hand-off, unanswered questions to the admin view, and new policy versions to the assistant. | Does everything in three and also says where each interface is tested and which team member owns it. |

**Technical review of mid-level engineers' work** [nice] · clause 2.1

Question: A mid-level engineer shows you an assistant answer that cites a policy but the cited text does not support the answer. How do you review it and what do you change in the team's process?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Fixes the single answer without explaining the cause. | Finds the cause for this answer but does not change how the team checks citations. | Finds the cause, explains it to the engineer, and adds a check for citation support to the review or test routine. | Does everything in three and also defines a measurable acceptance check for citation support that QA can run before M2. |

Red flags: Chooses technology before Discovery has agreed it with the Client.; Cannot explain how the confidence outcome reaches the HR hand-off.; Reviews only code style and ignores whether answers are supported by the policy documents.

### Backend engineer

**Hand-off triggers on low confidence or employee request** [MUST] · clause 2.2

Question: The Pellucid assistant must hand off to an HR agent when it is not confident or when the employee asks for a person. How would you design the triggers and what happens in the first minute after one fires?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes only one trigger or says the assistant will tell the employee to contact HR. | Describes both triggers but does not say how low confidence is decided or what happens after the trigger. | Describes both triggers, says low confidence is a threshold supplied by the assistant, and states that an HR agent is notified and the employee is told what happens next. | Does everything in three and also covers what happens when no agent is available and how the employee request for a person always overrides the confidence check. |

**Carrying conversation context to the HR agent** [MUST] · clause 2.2

Question: When a conversation is handed to an HR agent, what must the agent see so the employee does not have to repeat the question? How do you make sure it is saved reliably?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes only the last message or does not say what the agent sees. | Passes the conversation but does not say what is saved or how a failed hand-off is handled. | Passes the full conversation and the reason for hand-off, stores it so it survives a failure, and retries or flags a failed hand-off. | Does everything in three and also makes the hand-off safe to repeat without creating duplicate cases and records the outcome for the admin view. |

**Building without the provider and hosting fixed** [nice] · clause 2.2

Question: The language model provider and hosting platform are not decided until M1. How do you structure the hand-off work so you can start in Build whichever the Client picks?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits for the decisions or hard-codes assumptions about them. | Mentions keeping options open but gives no concrete boundary. | Keeps the hand-off logic behind a clear interface that depends only on a confidence result and a hand-off request, so provider and hosting changes do not touch it. | Does everything in three and also lists which parts will change after M1 and writes tests that run against the interface rather than a specific provider. |

Red flags: Treats hand-off as an optional extra rather than a Client requirement.; Names a specific vendor as the plan before Discovery has chosen one.; Cannot say what the HR agent sees when a conversation is handed off.

### Frontend engineer

**Admin view of unanswered questions** [MUST] · clause 2.3

Question: HR staff need to see unanswered questions in the Pellucid admin view. What does an HR person see on the list, and what can they do with each item?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a plain list with no detail about the content or HR actions. | Describes a list with the question text but does not say how HR sorts or acts on items. | Describes the question text, when it was asked and its status, lets HR sort and filter, and says what HR does next with each item. | Does everything in three and also describes how HR can see repeated questions and use them to decide which policy to update. |

**Policy version upload by HR** [MUST] · clause 2.3

Question: HR must be able to upload new versions of policies. How should the upload flow work, and how does HR know it succeeded?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file picker only and does not say what feedback HR receives. | Describes upload and a success message but does not cover a new version replacing an old one or upload errors. | Describes upload, clear error messages for rejected files, a visible confirmation, and which policy version is now current. | Does everything in three and also shows version history and lets HR see when the assistant starts using the new version. |

**Delivering the admin view with the stack still open** [nice] · clause 2.3

Question: The main language and framework for the admin view are decided in Discovery. What would you do in the first days of Build once they are known?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would learn it as they go with no plan. | Plans to set up the project but gives no output to show by the end of the first week. | Sets up the project in the chosen stack, agrees the data the view needs from the backend, and shows a first screen of unanswered questions. | Does everything in three and also agrees a mocked data shape with the backend engineer so the view can be built before the backend is ready. |

Red flags: Designs an admin view for end employees rather than HR staff.; Ignores what happens when an upload fails or a version is replaced.; Assumes a framework before it is chosen in Discovery.

### Integration engineer

**Channel integration for the assistant** [MUST] · clause 2.4

Question: The Client picks the employee channel for the Pellucid assistant during Discovery. How would you structure the integration so employees can ask questions and receive answers with citations on whichever channel is chosen?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes one channel only or says the channel does not matter. | Describes a generic connector but does not say how messages and citations are carried to and from the assistant. | Separates channel-specific code from the assistant interface, states how questions go in and answers with citations come out, and names what must be confirmed with the Client. | Does everything in three and also describes how the integration will handle a channel that cannot show citations in its normal format. |

**Channel choice questions for Discovery** [MUST] · clause 2.4

Question: What would you ask the Client in Discovery so the channel decision for M1 can be made quickly and correctly?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Asks which channel they prefer and nothing else. | Asks about preference and one constraint, such as who owns the channel, but does not connect it to delivery. | Asks about who can reach each option, how employees are identified, who approves access, and how the HR hand-off would work on that channel. | Does everything in three and also gives a recommendation with the effort of each option so the Client can decide in a single meeting. |

**Failure handling at the channel boundary** [nice] · clause 2.4

Question: What should an employee see when the assistant is not reachable from the channel, and how will the team know?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider failure. | Says an error message is shown but does not say what it says or how the team is told. | Shows a clear message to the employee and records the failure so the team can see it. | Does everything in three and also avoids duplicate answers when a message is retried. |

Red flags: Chooses the channel for the Client instead of confirming it in Discovery.; Mixes channel-specific code with the assistant logic.; Does not consider how an employee is identified on the channel.

### ML engineer

**Answers grounded in the 140 HR policy documents with citations** [MUST] · clause 2.1

Question: The Pellucid assistant answers employee questions using 140 HR policy documents and must cite them. How would you make sure each answer is based on the documents and that the citation points to the passage that supports it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will answer from its own knowledge or adds citations as a list of document names without checking support. | Retrieves from the documents but does not check that the citation supports the claim. | Draws the answer only from retrieved policy passages, cites the specific document and passage, and checks that the cited passage supports the statement. | Does everything in three and also handles conflicting or outdated policy versions by citing the current one and telling the employee when two documents disagree. |

**Declining to answer when policy does not support an answer** [MUST] · clause 2.1

Question: An employee asks something that none of the 140 policy documents covers. What does the assistant do, and how do you test that it does not invent an answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lets the assistant answer from general knowledge. | Says the assistant should say it does not know but gives no way to test it. | Has the assistant say it has no supported answer, produces a confidence outcome for the hand-off, and tests this with questions known to be outside the documents. | Does everything in three and also measures how often it wrongly declines and wrongly answers on a labelled question set and sets the threshold from that. |

**Evaluating answer quality before pilot sign-off** [nice] · clause 2.1

Question: How would you build and use a question set to decide the assistant is ready for the HR team pilot (M3)?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans informal spot checks. | Plans a question set but does not say who writes the answers or how results are judged. | Builds a question set with HR-validated expected answers and sources, defines pass criteria, and reports results before the pilot. | Does everything in three and also keeps it as a regression set that is re-run when a policy version changes. |

**Selecting a language model provider in Discovery** [nice] · clause 2.1

Question: The language model provider is open until M1. What do you measure to compare options for this assistant?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Picks based on name recognition. | Lists general criteria such as cost and quality without tying them to this project. | Compares options on answer quality against a sample of the policy questions, citation behaviour, cost per question and data handling constraints of the Client. | Does everything in three and also runs the comparison on a sample of real policy documents and presents the result for the M1 decision. |

Red flags: Lets the assistant answer without a supporting policy passage.; Cites a document without checking that it supports the statement.; Selects the model provider before Discovery without a comparison.

### QA engineer

**Testing answers and citations against the policy documents** [MUST] · clause 2.1

Question: How would you test that the Pellucid assistant answers correctly from the 140 HR policy documents and that each citation supports the answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests that the assistant responds, without checking correctness or citations. | Checks answers against expected text but does not check that citations support them. | Uses a set of questions with expected answers and sources, checks each citation supports the statement, and includes questions outside the documents. | Does everything in three and also re-runs the set when a policy version changes and reports changes in results. |

**Testing the hand-off to an HR agent** [MUST] · clause 2.2

Question: What test cases would you write for hand-off to an HR agent when the assistant is not confident or the employee asks for a person?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only that a hand-off can occur once. | Tests both triggers but not what the HR agent receives. | Tests both triggers, checks the HR agent receives the conversation and the reason, and checks the employee is told what happens next. | Does everything in three and also tests repeated requests, no agent available, and an employee request for a person during a confident answer. |

**Acceptance testing of admin view and channel** [nice] · clause 2.3

Question: How would you plan acceptance testing for the HR admin view (unanswered questions, policy uploads) and for the employee channel before M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans a general check that the screens load. | Plans to test the upload or the list but not both, or does not test the channel. | Writes test cases for the unanswered-question list, a policy upload, a rejected upload, and an employee question through the chosen channel. | Does everything in three and also agrees acceptance criteria with the HR team and runs them as the entry check for the pilot. |

Red flags: Tests only successful paths and not the cases where the assistant should decline or hand off.; Accepts a citation without reading the cited passage.; Writes test plans tied to a specific tool before the stack is decided.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has the SOW, the staffing plan, the milestones M1 to M3 and the open questions Q1 to Q4 and has met the Client contact. | Shared project plan lists the three milestones, owners for Q1 to Q4, and the Client contact. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Discovery sessions are scheduled with the Client to decide model provider, hosting, stack and channel. | Calendar invitations sent and a decision log created with one row per open question. | W5 |
| End of week 2 | Fri 12 Mar 2027 | Decisions for M1 are recorded or escalated with a named owner and a new date. | Decision log shows each open question as decided or escalated, and the team is told the outcome. | P1 |
| Day 30 | Tue 30 Mar 2027 | Build is running with a reporting rhythm and the criteria for pilot sign-off with the HR team drafted. | A status report has been sent to the Client and a draft sign-off criteria document is shared with HR. | W5 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and the four open decisions and agreed the Discovery approach with the delivery manager. | A written list of options and evaluation criteria for each open question is shared with the delivery manager. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Option comparisons for model provider, hosting, stack and channel are prepared and discussed with the Client. | A comparison document exists for each decision with a recommendation. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Agreed decisions are written as decision records and the solution design covers the assistant, hand-off, admin view and channel. | Decision records are approved by the Client and a design document shows interfaces between the four components. | P1 |
| Day 30 | Tue 30 Mar 2027 | Build engineers are working to the design and the first staging version of the assistant is being reviewed. | Reviewed pull requests exist for each workstream and a staging demo of the assistant answering is scheduled for M2. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has access to the project, the decision records and the hand-off requirement from the SOW. | Access confirmed by the tech lead and the engineer has summarised the hand-off requirement back to them. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Local environment runs in the agreed stack and the hand-off interface to the assistant is agreed with the ML engineer. | A running skeleton service and a written interface covering the confidence result and the employee request for a person. | W2 |
| End of week 2 | Fri 26 Mar 2027 | The first version of the hand-off flow runs end to end with test data. | A demonstration shows both triggers creating a hand-off with the conversation and reason visible to a test HR agent. | W2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off works in staging and failed hand-offs are handled. | Staging test run passes the hand-off cases written with QA, including a failed hand-off being retried or flagged. | P2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has access to the project, the decision records and the admin view requirement from the SOW. | Access confirmed by the tech lead and the engineer has summarised what HR needs to see and upload. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Admin project is set up in the agreed stack and the data needed for the unanswered question list is agreed with the backend engineer. | A running admin project and a written data shape for the question list and policy upload. | W3 |
| End of week 2 | Fri 26 Mar 2027 | The first screen of unanswered questions and the upload form are working against sample data. | A demonstration to the tech lead shows the list with sample questions and an upload with a visible success and error message. | W3 |
| Day 30 | Tue 13 Apr 2027 | Admin view works in staging with real hand-off and question data and has been shown to an HR representative. | Staging demo completed and the HR feedback is written down with actions. | P2 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has access to the project and the decision record for the employee channel. | Access confirmed and the engineer has noted the channel the Client chose and anything left unconfirmed. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Channel connection is set up in a test environment and the interface to the assistant is agreed with the ML engineer. | A test message sent from the channel reaches the assistant interface and a reply returns. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Questions and answers with citations flow through the channel and failures are recorded. | A demonstration shows an answer with citations on the channel and a logged failure case. | W4 |
| Day 30 | Tue 13 Apr 2027 | Channel integration works in staging and employee identification and access are confirmed with the Client. | Staging test passes with a Client-approved test account and the Client has confirmed access in writing. | P2 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has access to the project, the 140 HR policy documents and the model provider decision record. | Access confirmed and the engineer has listed the document formats and any documents that cannot be read. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Documents are loaded for retrieval and a first set of HR-validated questions with expected sources is started. | Retrieval returns a passage for sample questions and the question set exists with at least a first batch reviewed by an HR contact. | W1 |
| End of week 2 | Fri 26 Mar 2027 | The assistant answers sample questions with citations and declines when the documents do not support an answer. | Demonstration shows a supported answer with citation and a refusal for a question outside the documents, plus a confidence outcome passed to the hand-off interface. | W1 |
| Day 30 | Tue 13 Apr 2027 | Assistant is answering in staging and has been scored against the question set. | A written results report shows correct, unsupported and wrongly declined answers and is shared with QA and the tech lead. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has access to the project, SOW and decision records and understands the four workstreams. | Access confirmed and the engineer has summarised the test needs for the assistant, hand-off, admin view and channel to the tech lead. | P2 |
| End of week 1 | Fri 19 Mar 2027 | A test plan covers answers with citations, hand-off, admin view and channel. | Test plan document reviewed by the tech lead with cases for each workstream. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Test cases are ready and first runs are done on the earliest working pieces. | Recorded results from a first test run and defects raised with steps to reproduce. | P2 |
| Day 30 | Tue 13 Apr 2027 | Staging is tested against the plan and the entry criteria for the pilot are drafted for the HR team. | A test report for staging and a draft pilot entry checklist shared with the delivery manager. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 4.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
