# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:24 · model `sonnet`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **30 person-weeks** (the SOW gives no estimate).
- Peak: **4.5 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 0.5 | 0.5 | 0.5 | 4 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.5 | 0.5 | 3 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **1.5** | **4.5** | **4.5** | **30** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Employee channel:** Which channel will employees use to reach the assistant (for example chat tool, intranet or web)? The SOW says the Client chooses it during Discovery. (blocks: Integration engineer, Frontend engineer)
- **Hosting:** Where will the assistant and admin view be hosted? Hosting is to be decided in Discovery. (blocks: DevOps engineer, Backend engineer, Security engineer)
- **Language model provider:** Which language model provider and model will be used? This is to be decided in Discovery. (blocks: ML engineer, Backend engineer)
- **Technology stack:** What technology stack will be used for the backend, admin view and document handling? The SOW leaves the stack to be decided in Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Tech lead)

## Workstreams found in the SOW

- **W1 HR policy question-answering assistant with citations** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents
- **W2 Hand-off to an HR agent** (Backend engineer, S, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee-facing channel delivery (channel to be chosen in Discovery)** (Integration engineer, S, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management and delivery governance** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Discovery decision tracking** [MUST] · clause 4.1

Question: The Pellucid SOW leaves the employee channel, hosting, language model provider and technology stack to be decided in Discovery, and M1 is 'Channel, hosting and model choice agreed'. How would you track and close these four decisions so the Build phase can start on time?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will discuss the decisions in meetings. Names no owner, no deadline and no link to M1. | Lists some of the four decisions and assigns owners, but gives no closing date and no plan for what happens if the Client has not decided. | Names all four decisions (channel, hosting, model provider, stack), gives each an owner on the Client side and the Orbitline side, ties closure to M1, and says what is escalated and to whom if a decision is still open. | Meets the 'three' bar and also says which roles are blocked by each open decision, proposes a fallback or interim assumption for each, and says how the effect on Build start is reported to the Client. |

**Milestone and phase governance** [MUST] · clause 4.1

Question: The plan has three phases: Discovery (M1), Build (M2, assistant answering in staging) and Pilot (M3, HR team sign-off). How do you run delivery governance across them, and what evidence do you ask for before calling each milestone met?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes generic status reporting. Does not name the milestones or what proves them. | Names the milestones but accepts 'the team says it is done' as evidence for at least one of them. | Names M1, M2 and M3, gives a checkable piece of evidence for each (for example a written decision record, a demo in staging, a signed HR pilot sign-off), and says who accepts it. | Meets the 'three' bar and also describes how a missed milestone is flagged to the Client early, with the cause and the effect on the next phase. |

**Capacity and risk when the plan is incomplete** [MUST] · clause 4.1

Question: The staffing plan is marked 'needs_input' and there is no budget figure in the SOW. What do you tell the Client about team size and risk at the start, and what do you ask for?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the plan is final, or says nothing can be said until all inputs arrive. | Says the plan is provisional but does not say which parts (stack, hosting, model, channel, budget) are unknown. | Says the plan is provisional, names the open questions that affect roles (channel, hosting, model provider, stack), notes that the budget is missing, and asks the Client for those specific inputs. | Meets the 'three' bar and also says which roles' scope could change when each question is answered, and proposes a point in Discovery at which the plan is reconfirmed. |

**HR stakeholder engagement for the pilot** [nice] · clause 4.1

Question: M3 requires the HR team to sign off the pilot. How do you involve HR from Discovery onward so sign-off is not a surprise?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to contact HR only at the end of the pilot. | Plans some HR contact before the pilot but names no purpose or output. | Names HR contacts for Discovery, Build and Pilot, gives each a purpose (for example agree what counts as a good answer, review the admin view, accept pilot results), and records the sign-off criteria before Build ends. | Meets the 'three' bar and also describes how HR feedback from the pilot is logged and either acted on or explicitly declined with a reason. |

Red flags: Treats the unknown channel, hosting, model provider or stack as settled, or fills them in with an assumption without saying so.; Cannot say what evidence shows a milestone is met.; Proposes to change team size or dates by hand rather than re-running the sizing with updated facts.; Describes no escalation path when the Client does not decide in Discovery.

### Tech lead

**Architecture decisions made in Discovery** [MUST] · clause 2.1

Question: The SOW leaves the stack, hosting, channel and language model provider open until Discovery. How would you run the technical side of Discovery so M1 (channel, hosting and model choice agreed) is reached with decisions the team can build on?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a preferred approach without asking the Client any questions or stating criteria. | Lists the decisions needed but gives no criteria for choosing and no record of the reasoning. | Names the four decisions, states selection criteria for each tied to the SOW (140 policy documents with citations, hand-off to an HR agent, admin view with uploads, employee channel), and records each decision with its reason. | Meets the 'three' bar and also identifies dependencies between decisions (for example the channel affecting the hand-off and admin view) and says which decisions can be reversed cheaply and which cannot. |

**Technical integrity of the end-to-end flow** [MUST] · clause 2.2

Question: An employee asks a policy question on the chosen channel. The assistant answers with citations, or hands off to an HR agent if it is not confident or the employee asks for a person. Walk us through how you make sure the pieces built by different engineers fit into one working flow by M2.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the pieces separately and does not say how they connect. | Describes the flow but misses the hand-off trigger (low confidence or employee request) or the citation requirement. | Describes the flow from channel to answer with citations to hand-off, names the agreed boundary between the roles (answering, hand-off, channel), and says how integration is checked in staging before M2. | Meets the 'three' bar and also says what happens to the conversation when hand-off occurs and how a failure at each boundary is detected. |

**Handling HR policy content safely** [MUST] · clause 2.3

Question: HR can upload new policy versions through the admin view, and the assistant answers from the Client's 140 HR policy documents. What technical controls do you require so employees are never given an answer from a superseded policy version?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says HR should be careful about uploading the right version. | Mentions versioning but not how the assistant is made to use only the current version. | Requires that each upload has a version identity, that the assistant answers only from the current version, and that citations show which document and version were used. | Meets the 'three' bar and also describes how a withdrawn or replaced document is detected in earlier answers and how HR is told which questions it affected. |

**Review and mentoring of mid-level engineers** [nice] · clause 2.1

Question: Three mid-level engineers (ML, backend, frontend) will start together when Build begins. How do you review their work and share decisions during Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says reviews happen when someone asks. | Describes regular code review but not how design decisions are shared. | Describes a review routine for every change, a written record of design decisions, and a named point at which the three engineers' work is checked together. | Meets the 'three' bar and also describes how the tech lead's time (full-time across all phases) is split between reviewing, unblocking and Discovery decisions. |

Red flags: Names or insists on a specific technology before Discovery has decided the stack.; Cannot explain how the assistant's answers are tied to the current policy version.; Describes the architecture as a set of separate components with no agreed boundaries.; Dismisses the HR hand-off as an edge case.

### Backend engineer

**Hand-off trigger design** [MUST] · clause 2.2

Question: The SOW says the assistant must hand off to an HR agent when it is not confident or the employee asks for a person. How would you design the trigger and what information goes to the agent?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the assistant will pass the user to HR with no stated trigger conditions. | Covers one trigger (low confidence or employee request) but not both, or names no information passed to the agent. | Covers both triggers, says how a low-confidence decision is made available to the backend, and lists what the HR agent receives (the question, the conversation so far, the assistant's attempted answer and its sources). | Meets the 'three' bar and also says what the employee is told during hand-off, and how a hand-off that no agent picks up is detected and escalated. |

**Hand-off state and failure handling** [MUST] · clause 2.2

Question: An employee asks for a person but no HR agent is available, or the hand-off fails part way. What should the backend do, and how do you test it before the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not address failure; assumes an agent is always available. | Says the employee will be told to wait or try again, with no recorded state and no test. | Records the hand-off request so it is not lost, tells the employee what happens next, retries or queues the request, and names a test for each failure case. | Meets the 'three' bar and also says how HR sees the backlog of waiting hand-offs and how repeated failures are surfaced to the team. |

**Employee data and access in hand-off** [nice] · clause 2.2

Question: Hand-off passes an employee's HR question, which may be sensitive, to an HR agent. What do you do to limit who can see it and how long it is kept, given hosting is not yet decided?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not identify the question as sensitive. | Says access should be restricted but names no specific control. | Names who may see a hand-off (the receiving HR agent and authorised HR staff), says how access is enforced, asks the Client about retention, and notes that hosting decisions from Discovery affect where the data lives. | Meets the 'three' bar and also describes how access to hand-off records is logged so it can be reviewed. |

**Working before the hosting and model decisions** [nice] · clause 2.2

Question: Hosting and model provider are decided in Discovery, and your work starts in Build. How do you prepare so those decisions do not stall the hand-off work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says you will wait until everything is decided. | Says you will start work but names no assumptions. | Lists the decisions that affect your work (hosting, model provider, stack), states what you will confirm on the first day, and keeps the hand-off design separate from provider-specific details. | Meets the 'three' bar and also says how you would adapt if a decision changes late in Build. |

Red flags: Defines the hand-off only as a link to a contact address with no recorded request.; Ignores the employee-asks-for-a-person trigger and handles only low confidence.; Treats HR questions as non-sensitive.; Names a specific technology for hosting or the model before Discovery decides.

### Frontend engineer

**Unanswered questions view for HR** [MUST] · clause 2.3

Question: HR needs an admin view of unanswered questions. What do you show on that view and how do HR staff use it to improve the assistant?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a plain list of questions with no purpose for the HR user. | Shows the question and date but not the reason it was unanswered or how HR acts on it. | Shows the question, when it was asked, whether it was handed off, and a way for HR to filter or mark it as handled, and ties the view to what HR does next (for example upload a missing policy). | Meets the 'three' bar and also groups similar questions so HR can see the biggest gaps, and says how a HR user can confirm a gap is closed. |

**Policy upload flow** [MUST] · clause 2.3

Question: HR uploads new versions of policy documents in the admin view. Walk us through the screens and messages for an upload, including a wrong file or a failed upload.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file picker and a submit button only. | Covers a successful upload but not what the user sees on a wrong file or a failure. | Covers selecting the document, identifying which policy it replaces, confirming, and a clear message for a wrong file type or failed upload that tells the user what to do next. | Meets the 'three' bar and also shows the user the current and previous versions and lets HR confirm which version is live. |

**Usability for non-technical HR users** [MUST] · clause 2.3

Question: The HR team signs off the pilot (M3). How do you check that the admin view works for HR staff who are not technical, before sign-off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to test it yourself and report it works. | Plans to show HR the finished view at the end with no structured feedback. | Plans a walk-through with real HR staff during Build, gives them specific tasks (find unanswered questions, upload a policy version), notes where they hesitate, and fixes problems before the pilot. | Meets the 'three' bar and also sets a pass condition for each task before the session and records the result. |

**Admin view access control** [nice] · clause 2.3

Question: The admin view shows employee questions and allows policy uploads. Who should be allowed to use it, and how do you make sure others cannot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not address who can access it. | Says it needs a login without saying who gets access. | Says only authorised HR staff may view questions or upload policies, asks the Client how those people are identified, and treats the question list as sensitive. | Meets the 'three' bar and also distinguishes viewing from uploading permissions and says how access changes are recorded. |

Red flags: Designs the admin view for developers rather than HR staff.; Plans no handling of failed or wrong uploads.; Names a front-end technology before the stack is decided.; Does not ask which channel the employee uses even though it may affect shared screens or content.

### Integration engineer

**Channel selection support in Discovery** [MUST] · clause 2.4

Question: The Client chooses the employee channel during Discovery. What questions do you ask the Client and what do you tell them about each option so the choice is informed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits to be told the channel and asks nothing. | Asks which channel the Client prefers but does not raise any constraints. | Asks who the employees are and where they already work, who administers the channel on the Client side, what identity and access rules apply, and what each option means for delivering answers with citations and for hand-off. | Meets the 'three' bar and also gives the Client a short comparison of the options against these points and recommends one with a reason. |

**Delivering citations and hand-off through the channel** [MUST] · clause 2.4

Question: Whatever channel is chosen, employees must see answers with citations and be able to reach an HR agent. How do you check that the channel can carry both?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Assumes any channel can carry both. | Checks that text answers can be shown but does not check citations or hand-off. | Lists what the channel must support (showing the answer, showing citations, letting the employee ask for a person, passing the request to the hand-off), tests each in staging, and reports gaps to the tech lead. | Meets the 'three' bar and also proposes a workaround for each gap and says how the employee will be told when the channel cannot show something. |

**Employee identity and privacy on the channel** [nice] · clause 2.4

Question: Employees ask HR questions that may be personal. How do you handle who the employee is and what is stored when they use the channel?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider identity or privacy. | Mentions privacy but not what is stored or who can see it. | Says how the employee is identified on the channel, what is stored about each conversation, who can see it, and asks the Client for retention rules. | Meets the 'three' bar and also describes how an employee can have their conversation removed on request, if the Client's rules allow it. |

**Part-time engagement across Build and Pilot** [nice] · clause 2.4

Question: You are part time during Build and Pilot. How do you keep the channel work moving and make sure the team can reach you on blockers?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says you will respond when asked. | Gives available hours but no plan for blockers. | States your working hours, sets a daily or regular check-in with the tech lead, and keeps a written list of channel open items. | Meets the 'three' bar and also describes handing over setup knowledge so the channel could be supported by others if you are unavailable. |

Red flags: Assumes the channel before the Client has decided.; Does not check whether the channel can carry citations or hand-off.; Ignores identity and privacy of employee conversations.; Names a specific chat tool, intranet product or web framework before the Client has chosen.

### ML engineer

**Answers grounded in the 140 policy documents with citations** [MUST] · clause 2.1

Question: The assistant must answer employee questions using the Client's 140 HR policy documents and show citations. How do you make sure each answer comes from those documents and that the citation points to the right place?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will be told to use the policies and trusts it to do so. | Describes retrieving from the documents but does not describe how the citation is checked against the answer. | Describes how the 140 documents are prepared for use, how the answer is limited to what was found, how each citation identifies the document and the section used, and how a wrong citation is detected in testing. | Meets the 'three' bar and also describes how documents that conflict or overlap are handled, and what the assistant says when it relies on one. |

**Confidence and the decision to hand off** [MUST] · clause 2.1

Question: The assistant must hand off to an HR agent when it is not confident. How do you decide that an answer is not confident enough, and how do you set and check the threshold before the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will know when it is unsure, with no measure or test. | Names a confidence signal but sets no threshold and does not say how it is checked against real questions. | Names the signal used, sets a threshold using a set of example HR questions that includes questions the documents do not answer, and reports how many wrong answers were kept and how many correct answers were handed off. | Meets the 'three' bar and also says how the threshold is adjusted from pilot results and agreed with HR, and how the backend is told the reason for hand-off. |

**Evaluation with HR-style questions** [MUST] · clause 2.1

Question: How do you show the HR team before M3 that the assistant answers correctly across the 140 policy documents?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tries a few questions by hand and reports that it works. | Builds a list of questions but does not record expected answers or the document that should be cited. | Builds a question set with HR input, records the expected answer and source for each, scores each answer and citation, and shares the results and failures with the tech lead. | Meets the 'three' bar and also re-runs the set whenever a policy version or model setting changes and reports any change in results. |

**Working before the model provider decision** [nice] · clause 2.1

Question: The language model provider and model are decided in Discovery and your work starts in Build. How do you prepare so the choice does not stall the answering work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says you will wait until the model is chosen. | Says you will start but names no assumptions or questions. | Lists what you need from the decision (model, data handling terms, limits on document size), asks the Client for them on the first day, and keeps the answering design separate from provider-specific details. | Meets the 'three' bar and also says how you would compare the result if the provider or model changes late in Build. |

Red flags: Names a specific model provider, model or tool before Discovery has decided.; Accepts answers without checking that the citation supports them.; Has no way to measure when the assistant should hand off.; Treats the 140 documents as one block with no handling of versions.

### QA engineer

**Test plan for the end-to-end flow** [MUST] · clause 2.1

Question: M2 is 'Assistant answering in staging'. How do you plan testing of the full flow from employee question to cited answer or hand-off, when the channel and hosting are not yet decided?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says you will test everything once it is built. | Lists test areas but does not link them to M2 or say what is blocked by the open channel and hosting decisions. | Lists the test areas (answers with citations, hand-off, channel delivery, admin view), says what can start before the channel and hosting are decided, and states what must be in staging before M2 can be called met. | Meets the 'three' bar and also says how the plan is updated once Discovery decisions are made and how test results are shown to the delivery manager. |

**Testing citations and hand-off** [MUST] · clause 2.2

Question: How do you test that every answer carries a correct citation, and that hand-off happens when the assistant is not confident or the employee asks for a person?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Checks that answers appear and does not check citations or hand-off. | Tests hand-off on one trigger only, or checks that a citation exists without checking it supports the answer. | Tests both hand-off triggers, includes questions the documents do not answer, checks each citation against the source document, and records pass or fail per case. | Meets the 'three' bar and also tests failure cases (no agent available, hand-off interrupted) and reports defects with steps to repeat them. |

**Admin view acceptance with HR** [MUST] · clause 2.3

Question: HR can see unanswered questions and upload new policy versions. How do you test this before HR signs off the pilot at M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Clicks through the screens once. | Tests a successful upload and the question list but not wrong files, failed uploads or an updated policy being used in answers. | Tests viewing unanswered questions, a valid upload, a wrong file and a failed upload, and checks that after an upload the assistant answers from the new version. | Meets the 'three' bar and also checks that unauthorised users cannot reach the view and agrees pass conditions with HR before the pilot. |

**Test data and privacy** [nice] · clause 2.2

Question: HR questions can be personal. What data do you use in testing and how do you keep real employee information out of test records?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses real employee questions without asking. | Says to avoid personal data but gives no source for test questions. | Uses made-up or approved questions, asks the Client what may be used, and keeps test conversations and hand-offs separate from real ones. | Meets the 'three' bar and also describes how test records are removed after the pilot. |

Red flags: Reports a pass without recording the test cases and results.; Does not test the hand-off or checks only one trigger.; Does not check that citations support the answer.; Names a specific test tool before the stack is decided.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Holds a kickoff with the Client naming the four open decisions (channel, hosting, model provider, stack) and their owners. | A decision log exists with each of the four items, a Client owner, an Orbitline owner and a target for closing. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Agrees with the Client how and when each open question will be answered and gets the budget question raised. | Client replies recorded in the decision log and the budget request is logged as open or answered. | W5 |
| End of week 2 | Fri 12 Mar 2027 | Closes the Discovery decisions and asks for the plan to be reconfirmed with the answers. | Written record of the channel, hosting and model choice accepted by the Client, which is the evidence for M1, and a request to re-run the sizing. | P1 |
| Day 30 | Tue 30 Mar 2027 | Runs Build governance with agreed milestone evidence and HR contacts for sign-off. | A written list of evidence for M2 and M3, named HR sign-off contacts, and a status report sent to the Client. | W5 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Reviews the SOW and lists the technical questions for the Client on channel, hosting, model provider and stack. | A written question list shared with the delivery manager and sent to the Client. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Gathers Client answers and drafts selection criteria for each decision tied to the SOW. | A draft decision record with criteria and options for each of the four decisions. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Finalises the technical decisions with the Client and defines the boundaries between answering, hand-off, channel and admin view. | Signed-off decision record for M1 and a one-page flow showing who owns each boundary. | P1 |
| Day 30 | Tue 30 Mar 2027 | Has the Build team working to the agreed design with a review routine in place. | Written design decisions, reviews recorded for each change, and a first integrated check of the flow in staging. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the hand-off requirement and the Discovery decision record and lists what is still unknown for hosting and the model provider. | A short list of confirmed and open items sent to the tech lead. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Designs the hand-off triggers and the information sent to the HR agent. | A design note covering both triggers, the hand-off record and what the agent receives, reviewed by the tech lead. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Builds the hand-off request record and handles the case of no agent available. | Working hand-off in staging that stores the request and shows the employee a next step, with a passing test for each failure case. | W2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off works with the answering and channel parts in staging and access to hand-off data is limited. | A demo of both triggers end to end, and a note on who can see hand-off records and the retention question put to the Client. | P2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the admin view requirement and lists questions for HR on who will use it and what they need to see. | A list of questions sent to the delivery manager for the HR contacts. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Sketches the unanswered-questions view and the policy upload flow and reviews them with HR staff. | Sketches reviewed with at least one HR user, with their comments recorded. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Builds the first working version of the question list and the upload screens, including wrong file and failed upload messages. | Working screens in staging that show the question list and handle a valid, wrong and failed upload. | W3 |
| Day 30 | Tue 13 Apr 2027 | Runs a task-based session with HR staff and fixes the problems found. | A session record with tasks, results and fixes, and a list of who may access the view agreed with the Client. | P2 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the channel requirement and the Discovery decisions and confirms which channel has been chosen. | Channel decision from the decision record noted, or an open question raised with the tech lead if it is not decided. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Lists what the chosen channel must support (answer, citations, ask for a person, pass to hand-off) and the identity and access rules. | A checklist reviewed with the tech lead and the Client contact who administers the channel. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Connects the channel to the assistant in staging and tests each item on the checklist. | Test results for each checklist item, with gaps reported to the tech lead. | W4 |
| Day 30 | Tue 13 Apr 2027 | Employees on the channel can get answers with citations and reach a hand-off in staging, and privacy questions are put to the Client. | A demo on the channel in staging, and written Client answers or open items on identity and retention. | P2 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the answering requirement and confirms what has been decided about the model provider. | A note listing the model decision and the data handling and size questions still open, sent to the tech lead. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Gets the 140 policy documents and builds a question set with HR input, including questions the documents do not answer. | A question set with expected answers and expected source documents agreed with an HR contact. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Produces first answers from the policy documents with citations and measures them against the question set. | A results table of answer and citation correctness for each question, with failures listed. | W1 |
| Day 30 | Tue 13 Apr 2027 | Sets the hand-off confidence threshold and shares it with the backend engineer. | A written threshold with the test results behind it, agreed with the tech lead and demonstrated in staging. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the SOW and the Discovery decision record and lists the test areas and the decisions that block them. | A draft test plan listing answers with citations, hand-off, channel delivery and admin view, with open decisions marked. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Agrees the test plan and the evidence needed for M2 with the tech lead and the delivery manager. | A test plan accepted by both, with test data rules confirmed with the Client. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Runs the first tests on the parts available in staging, including both hand-off triggers and citation checks. | Recorded pass or fail for each test case and defects logged with steps to repeat them. | P2 |
| Day 30 | Tue 13 Apr 2027 | Shows the status of the end-to-end flow against M2 and prepares pilot acceptance checks with HR. | A test report to the delivery manager, and pass conditions for the admin view agreed with an HR contact for the pilot. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 3.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
