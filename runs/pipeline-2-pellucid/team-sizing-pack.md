# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 19:25 · model `sonnet`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **40.5 person-weeks** (the SOW gives no estimate).
- Peak: **6.25 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 0.5 | 0.5 | 0.5 | 4 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.75 | 4.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | rule: QA floor |
| **Team FTE** | | **1.5** | **6.25** | **6.25** | **40.5** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Technology stack:** What main programming language and framework will be used for the assistant, admin view and back end? The SOW leaves this to Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Tech lead)
- **Hosting platform:** Which hosting platform will the solution run on? The SOW leaves this to Discovery. (blocks: DevOps engineer, Backend engineer)
- **Language model provider:** Which language model provider will power the assistant? The SOW leaves this to Discovery. (blocks: ML engineer)
- **Employee channel:** Which channel will employees use to reach the assistant (for example Teams, Slack, web or intranet)? The Client chooses this in Discovery. (blocks: Integration engineer, Frontend engineer)

## Workstreams found in the SOW

- **W1 Policy question-answering assistant with citations** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to HR agent** (Backend engineer, M, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel integration** (Integration engineer, M, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Discovery planning to reach M1 with open decisions** [MUST] · clause 4.1

Question: The Pellucid SOW leaves the employee channel, hosting platform and language model provider to Discovery, and M1 is 'Channel, hosting and model choice agreed'. How would you run the Discovery phase so those three decisions are made and recorded by the end of it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a generic meeting schedule and does not name the three decisions or who must make each one. | Names the three decisions but does not assign a decision owner (Client or Orbitline) or say how each decision is recorded. | Names the three decisions, says the Client chooses the channel, assigns an owner and a due point for each, and says the decisions are written down and confirmed with the Client to close M1. | Does everything in three and also says what happens to the plan if a decision slips, such as which Build work is blocked and what is escalated, and ties it to the roles blocked by each open question. |

**Open-question and dependency tracking** [MUST] · clause 4.1

Question: Four items are open at the start: technology stack, hosting, model provider and employee channel. Each blocks specific engineers. How would you track them and report their impact to the Client?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to 'keep an eye on' the items with no log, owner or reporting rhythm. | Keeps a list of open items but does not link each to the roles or workstreams it blocks. | Keeps a log with owner, due point and the blocked roles for each item, and reports status to the Client at a regular rhythm. | Does everything in three and also states the trigger for escalation, such as an item still open when Build is about to start, and what the Client is asked to decide. |

**Pilot sign-off management for M3** [nice] · clause 4.1

Question: M3 is 'Pilot with the HR team signed off'. How would you agree the sign-off criteria with Pellucid HR and collect the evidence during the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes sign-off as a final meeting with no criteria agreed beforehand. | Mentions criteria but they are vague, such as 'HR is happy', with no evidence source. | Agrees written criteria with HR before the pilot starts, names the evidence collected (for example unanswered questions and hand-offs) and names who signs. | Does everything in three and also describes how pilot findings feed a fix list with owners before sign-off, and how disagreement on a criterion is resolved. |

**Delivery governance across a staged team** [nice] · clause 4.1

Question: The delivery manager and tech lead start in Discovery, and the engineers and QA join for Build. How would you onboard the late joiners so Build produces 'Assistant answering in staging' for M2?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not describe any hand-over for late joiners. | Plans a kickoff meeting but gives no outputs the joiners can rely on. | Names what late joiners receive (decisions from M1, workstream scope, the staging target for M2) and who walks them through it. | Does everything in three and also names how you confirm each joiner has understood their workstream before work starts. |

Red flags: Proposes to change team size, roles or dates on his or her own instead of raising it with the Client.; Treats the channel, hosting or model decision as already made.; Cannot say who signs off M3.

### Tech lead

**Technology decision-making in Discovery** [MUST] · clause 2.1

Question: The SOW does not fix the language, framework, hosting platform or language model provider for the Pellucid helpdesk assistant. How would you choose them in Discovery, and what would you record so the engineers can start Build?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a preferred technology without criteria, or says the choice does not matter. | Lists criteria such as cost and team skills but does not connect them to the assistant, admin view, hand-off or channel work. | States criteria tied to this project (citations over 140 HR policy documents, hand-off to an HR agent, admin uploads, the Client's channel), compares options against them and records the decision with reasons. | Does everything in three and also says which decisions are hard to reverse, sets an order for making them, and says how the Client confirms them for M1. |

**Design for a citation on every answer** [MUST] · clause 2.1

Question: Every answer must carry a citation to the policy. Describe the design you would set for the assistant so an answer without a valid citation can never reach an employee.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will be told to cite, with no check on the output. | Includes a check that a citation exists but not that it points to a real policy that supports the answer. | Defines a rule that an answer is returned only with a citation to a policy in the document set, and states what happens when none can be produced (decline or hand-off). | Does everything in three and also covers how a citation stays correct when HR uploads a new policy version, and how the rule is tested. |

**Integration design across assistant, hand-off, admin view and channel** [MUST] · clause 2.2

Question: The assistant, the hand-off to an HR agent, the HR admin view and the employee channel are built by four different engineers. How would you define the interfaces between them before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the engineers will agree interfaces as they go. | Names the components but not what data passes between them. | Names each interface and the data crossing it (question, answer, citation, confidence, hand-off request, unanswered question, policy upload) and who owns each side. | Does everything in three and also says how interface changes are communicated and tested so staging for M2 is not broken. |

**Review standards and technical risk** [nice] · clause 2.1

Question: Build is short and runs in parallel across four workstreams. What would you review yourself, what would you delegate, and which technical risks would you raise with the delivery manager first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says he or she will review everything or nothing, with no risks named. | Names a review practice but no project risks. | Names what is reviewed (for example citation rule, hand-off trigger, policy upload handling) and at least two project risks such as unconfirmed channel or model, with a way to raise them. | Does everything in three and also sets review timing against the staging milestone and says how risks change the plan without changing agreed scope. |

Red flags: Commits to a named language, platform or model provider before Discovery decides.; Accepts answers without citations as 'good enough' for the pilot.; Does not involve the Client in the channel, hosting or model decisions.

### Backend engineer

**Hand-off trigger logic** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident or when the employee asks for a person. How would you build the trigger so both cases are detected and handled?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Covers only one of the two cases, or leaves the trigger to the user to click. | Covers both cases but does not say where the confidence signal comes from or how a request for a person is recognised. | Covers both cases, takes a confidence signal from the assistant with a defined threshold, recognises an explicit request for a person, and says what the employee sees. | Does everything in three and also says how the threshold is adjusted from pilot results and how false hand-offs and missed hand-offs are measured. |

**Context passed to the HR agent** [MUST] · clause 2.2

Question: When a Pellucid employee is handed to an HR agent, what information should the agent receive, and how would you make sure the employee does not have to repeat the question?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Sends only a notice that a hand-off happened. | Sends the question but not the assistant's attempted answer or the reason for the hand-off. | Sends the employee's question, the conversation so far, any answer or citation attempted and the reason for the hand-off (low confidence or requested person). | Does everything in three and also covers what is stored, how long, and how handed-off questions appear in the HR admin view as unanswered. |

**Failure and wait handling in hand-off** [nice] · clause 2.2

Question: What should happen if the hand-off is triggered and no HR agent is available, or the hand-off service fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider the failure case. | Says to show an error message but does not preserve the request. | Preserves the request, tells the employee what will happen next and records the failed hand-off so it can be retried or followed up. | Does everything in three and also says how failures are surfaced to the team and tested in staging. |

**Working before the stack is chosen** [nice] · clause 2.2

Question: The language, framework and hosting for this project are decided in Discovery. How would you prepare for the hand-off work before they are known, and what would you do in your first days after they are fixed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says he or she cannot start until the stack is known. | Plans to read the SOW but names no concrete preparation. | Prepares technology-neutral artefacts such as the hand-off flow and data to pass, then sets up the chosen environment and a first working path. | Does everything in three and also names risks the stack choice may introduce for hand-off and raises them with the tech lead. |

Red flags: Treats hand-off as a link to an email address with no context passed.; Ignores the case where the employee asks for a person but the assistant is confident.; Assumes a hosting platform before Discovery decides.

### Frontend engineer

**Unanswered-questions view for HR** [MUST] · clause 2.3

Question: HR needs to see unanswered questions in the admin view. What would that screen show, and how would HR use it to decide which policy needs updating?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a plain list of messages with no fields or actions. | Lists fields such as question text and date but not how HR acts on them. | Shows the question, when it was asked, why it was unanswered (no answer or hand-off) and supports filtering or grouping so HR can find gaps in policy. | Does everything in three and also describes how HR marks a question as dealt with and how repeated questions are grouped. |

**Policy version upload flow** [MUST] · clause 2.3

Question: HR uploads new versions of policies in the admin view. Walk through the upload flow, including what HR sees when a policy replaces an earlier version.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file input with no feedback or version information. | Shows success or failure but does not show which policy and version are affected. | Lets HR pick the policy being replaced, shows the current and new version, confirms before replacing and shows clear errors for a bad file. | Does everything in three and also covers how HR sees that the new version is live for the assistant and how a wrong upload is corrected. |

**Usability for non-technical HR staff** [nice] · clause 2.3

Question: The HR team at Pellucid will use the admin view in the pilot. How would you check that HR staff can complete both tasks without help from engineers?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not plan any check with HR users. | Plans an internal review only. | Runs a task-based walkthrough with HR users for both tasks, records where they struggle and fixes them before the pilot. | Does everything in three and also defines a pass measure for each task and re-tests after the fixes. |

**Access to the admin view** [nice] · clause 2.3

Question: The admin view lets people upload policy documents and read employee questions. What would you ask the Client and the tech lead about who can open it, and how would you build for the answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider who can open it. | Says it needs a login but not who is allowed. | Asks who in HR is allowed to view and who may upload, and builds the screens so those permissions are enforced. | Does everything in three and also notes that employee questions can be sensitive and asks how they should be shown and retained. |

Red flags: Designs the admin view without speaking to HR users.; Overwrites a policy on upload with no confirmation or version information.; Builds for a specific channel's interface when the admin view is separate from the employee channel.

### Integration engineer

**Channel selection input for Discovery** [MUST] · clause 2.4

Question: The Client chooses the employee channel during Discovery. What would you find out about each candidate channel, and what would you present so the Client can choose for M1?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Recommends a channel without comparing options. | Compares channels on popularity or preference only. | Compares options on what they allow for this assistant (sending answers with citations, supporting hand-off to a person, identifying the employee, access for Pellucid staff) and presents the comparison to the Client. | Does everything in three and also states the effort and risk for each option and a recommendation with reasons the Client can accept or reject. |

**Delivering answers with citations and hand-off in the channel** [MUST] · clause 2.4

Question: Whatever channel is chosen, each answer must show its policy citation and the employee must be able to reach an HR agent. How would you make sure both work within the channel's limits?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the channel will just show the text. | Handles the citation or the hand-off but not both. | Describes how the citation is shown in the channel's message format and how a request for a person is passed to the hand-off, and names what to do if the channel cannot show something. | Does everything in three and also tests the display with a long answer and several citations and says what fallback the employee sees. |

**Employee identity and message reliability** [nice] · clause 2.4

Question: Employees will message the assistant from the Client's channel. How would you handle identifying the sender, repeated or lost messages and the channel being unavailable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider these cases. | Covers one of the three cases. | Covers all three: how the sender is identified, how duplicate or lost messages are detected and what happens when the channel is down. | Does everything in three and also describes monitoring so the team sees failures before employees report them. |

**Working with the Client's channel owners** [nice] · clause 2.4

Question: Connecting to the Client's chosen channel may need approvals or access from Pellucid. How would you identify and request what you need so Build is not delayed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits until Build to ask. | Asks for access but does not say who or by when. | Lists the approvals and access needed after the choice, names the Pellucid owner of each and requests them at once through the delivery manager. | Does everything in three and also prepares a fallback test setup so work continues while access is pending. |

Red flags: Starts building for a specific channel before the Client has chosen it.; Ignores that citations must be visible in the channel.; Does not plan how an employee reaches a person from within the channel.

### ML engineer

**Grounding answers in the 140 HR policy documents** [MUST] · clause 2.1

Question: The assistant must answer using only Pellucid's 140 HR policy documents and cite the policy for every answer. How would you make the answers come from those documents and how would you produce the citation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Relies on the model's general knowledge or says it will be 'told' to use the documents. | Retrieves from the documents but does not link the citation to the passage actually used. | Finds the relevant policy passages, builds the answer from them and produces a citation to the policy used, and says what happens when no passage supports an answer. | Does everything in three and also handles questions that span several policies, with a citation for each, and explains how document structure affects how the 140 documents are prepared. |

**Confidence and declining to answer** [MUST] · clause 2.1

Question: The hand-off to an HR agent depends on knowing when the assistant is not confident. How would you produce a confidence signal for each answer and decide when the assistant should not answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not produce a signal or relies on the model saying it is sure. | Produces a signal but does not check that it matches actual answer quality. | Defines a signal (for example support from retrieved policy text), sets a threshold using a set of test questions and passes the signal to the hand-off. | Does everything in three and also reports how often the threshold wrongly answers or wrongly declines and plans to adjust it from pilot results. |

**Evaluating answer and citation accuracy** [MUST] · clause 2.1

Question: How would you test, before the pilot with HR, that answers are correct and that every citation points to a policy that really supports the answer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests by trying a few questions by hand. | Uses a set of questions but checks only the answer text, not the citation. | Builds a question set with expected policy sources from the Client's documents, checks answer correctness and citation correctness separately and reports both results. | Does everything in three and also has HR review a sample, covers questions the documents cannot answer, and tracks results across changes. |

**Handling new policy versions and model choice** [nice] · clause 2.1

Question: HR will upload new policy versions, and the language model provider is chosen in Discovery. How would you make sure answers use the latest version, and what would you compare when the provider is chosen?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not address updates or provider comparison. | Addresses only one of them, or says to re-run everything by hand. | Updates the searchable content when a version is uploaded so old text is not cited, and compares providers on answer quality over the Client's documents, citation behaviour and cost. | Does everything in three and also says how the old version is handled for past answers and how switching providers later would be tested. |

Red flags: Allows answers without a citation to a Pellucid policy.; Assumes the model provider before Discovery decides.; Has no way to measure whether answers are correct.

### QA engineer

**Testing citation correctness** [MUST] · clause 2.1

Question: Every assistant answer must cite a Pellucid HR policy. How would you design tests that catch missing, wrong or out-of-date citations before the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to ask a few questions and see if a citation appears. | Checks that a citation is present but not whether it supports the answer. | Uses questions with known source policies, checks that a citation is present, points to the correct policy and supports the answer, and records failures with the question. | Does everything in three and also tests questions with no answer in the documents and answers after a policy version is replaced. |

**Testing hand-off to an HR agent** [MUST] · clause 2.2

Question: Hand-off must happen when the assistant is not confident or the employee asks for a person. What test cases would you write, and what counts as a pass?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only that a hand-off can be triggered once. | Tests both triggers but does not check what the agent receives. | Tests both triggers, differently phrased requests for a person, and checks the agent receives the question and context, with a stated pass condition for each case. | Does everything in three and also tests the failure case where no agent is available and checks for wrongly triggered or missed hand-offs. |

**Testing the HR admin view** [nice] · clause 2.3

Question: How would you test that unanswered questions appear in the admin view and that uploading a new policy version works end to end?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Checks that the pages open. | Tests the upload or the unanswered list but not the effect on the assistant. | Tests that unanswered and handed-off questions appear in the view, that an upload shows the right version, and that the assistant then cites the new version. | Does everything in three and also tests bad files, repeated uploads and the correction of a wrong upload. |

**Staging and pilot readiness** [nice] · clause 2.4

Question: M2 is 'Assistant answering in staging' and M3 is a pilot with the HR team. How would you decide the assistant is ready for each, and how would you test it in the channel the Client picks?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives no criteria for either milestone. | Gives criteria for staging only and does not address the channel. | Defines exit checks for M2 and entry checks for the pilot, and runs the key journeys (question, citation, hand-off) through the chosen channel. | Does everything in three and also reports open defects by severity to the delivery manager with a recommendation on readiness. |

Red flags: Tests only the answer text and not the citation.; Plans channel testing before the channel is chosen.; Passes the build without testing the hand-off failure case.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Read the SOW, the phase plan and the four open questions, and hold the kickoff with the Client contact for Discovery. | Kickoff held; the open-question log (technology stack, hosting, model provider, channel) exists with an owner for each. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Agree with the Client how and when the channel, hosting and model decisions will be made, and start a risk and decision log. | A decision schedule is shared with the Client and the tech lead; the log is in use. | W5 |
| End of week 2 | Fri 12 Mar 2027 | Close Discovery with the decisions recorded and the Build joiners ready to start. | M1 decisions confirmed in writing by the Client; onboarding material for the incoming engineers and QA is ready. | P1 |
| Day 30 | Tue 30 Mar 2027 | Run a regular status report to the Client and have the pilot sign-off criteria drafted for HR review. | At least two status reports sent; a draft of the M3 sign-off criteria is with Pellucid HR. | P3 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Read the SOW clauses for the four engineering workstreams and list the technical questions Discovery must settle. | A written list of technical questions covering stack, hosting and model provider is shared with the delivery manager. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Draft the option comparison for stack, hosting and language model provider against this project's needs. | A comparison document is reviewed with the Client technical contact. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Record the agreed technical decisions and define the interfaces between the assistant, hand-off, admin view and channel. | A decision record and an interface outline are accepted by the Client for M1 and shared with the engineers. | P1 |
| Day 30 | Tue 30 Mar 2027 | Have reviews running for each workstream and a working path toward staging. | Review comments exist on each workstream's work; a first end-to-end path from question to cited answer runs in the development environment. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the hand-off clause and the Discovery decisions, and get access to the code, environment and tracker. | Access confirmed by the tech lead; a short summary of the hand-off requirement is written in your own words. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Set up the development environment on the chosen stack and agree the hand-off data with the tech lead and ML engineer. | The environment runs; a written definition of the hand-off request and the context passed is agreed. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Deliver a first working hand-off for the 'employee asks for a person' case. | A demo in the development environment shows a request reaching the HR agent side with the question and context. | W2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off works for both triggers, including low confidence, in staging. | Staging demo shows both triggers; QA has run the hand-off test cases and open defects are logged. | P2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the admin view clause and the Discovery decisions, and get access to the code, environment and tracker. | Access confirmed; a short written summary of the two HR tasks (see unanswered questions, upload policy versions). | W3 |
| End of week 1 | Fri 19 Mar 2027 | Agree screen outlines for both tasks with an HR contact through the delivery manager. | Outlines are reviewed by the HR contact and comments are recorded. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Deliver a first working unanswered-questions screen using sample data. | A demo in the development environment shows the list with the agreed fields. | W3 |
| Day 30 | Tue 13 Apr 2027 | Both admin tasks work in staging, including the policy version upload. | Staging demo of an upload replacing a policy version; QA has run the admin view test cases and open defects are logged. | P2 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the channel clause and the Discovery channel decision, and get access to the code, environment and tracker. | Access confirmed; a written list of what the chosen channel requires from Pellucid. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Request the channel access and approvals from Pellucid and confirm how citations and hand-off will appear in the channel. | Requests sent through the delivery manager with a named Pellucid owner each; a short design note on message format is agreed with the tech lead. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Deliver a first message round trip between the channel and a stub of the assistant. | Demo shows a test message in the channel and a reply displayed back. | W4 |
| Day 30 | Tue 13 Apr 2027 | The real assistant answers in the channel with citations in staging, and a request for a person reaches hand-off. | Staging demo of a cited answer and a hand-off request in the channel; QA has run the channel journeys and open defects are logged. | P2 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the assistant clause, get access to the 140 HR policy documents and review the Discovery model decision. | Access to the documents confirmed; a written note on the document formats and any that cannot be read. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Build the first question set with expected source policies and prepare the documents for the assistant to search. | The question set is reviewed by the tech lead; the documents are searchable in the development environment. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Deliver a first assistant that answers with a citation to the policy used. | A demo answers sample questions with citations; the first accuracy and citation results on the question set are reported. | W1 |
| Day 30 | Tue 13 Apr 2027 | The assistant supplies a confidence signal to hand-off and handles an updated policy version in staging. | Staging demo shows low-confidence questions declined or handed off, and a replaced policy being cited; updated evaluation results are shared. | P2 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Read the SOW clauses for the assistant, hand-off, admin view and channel, and the milestones M2 and M3. | A list of testable requirements drawn from those clauses is shared with the tech lead. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Write the test plan covering citations, hand-off triggers, admin tasks and channel journeys. | The test plan is reviewed by the tech lead and delivery manager and pass conditions are stated. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Run the first test cycle on the first available builds. | A test result report with defects logged against workstreams is shared with the engineers. | P2 |
| Day 30 | Tue 13 Apr 2027 | Give a readiness view for M2 in staging and prepare the pilot test checks. | A written staging readiness report with open defects by severity; pilot entry checks are agreed with the delivery manager. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 4.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
