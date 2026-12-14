# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 19:26 · model `sonnet`

> **Status: NEEDS INPUT.** The SOW leaves key choices open. The plan below is provisional and the scorecards are technology-neutral. Answer the open questions, update the SOW facts and run again before hiring.

## Summary

- Total effort: **39 person-weeks** (the SOW gives no estimate).
- Peak: **6 FTE** in P2.
- Roles to fill: 7. Not staffed on purpose: 0 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-6) | P3 (7-8) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 0.5 | 0.5 | 0.5 | 4 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 8 | Mon 01 Mar 2027 | Mon 08 Feb 2027 | rule: governance |
| Backend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.2 |
| Frontend engineer | mid | · | 1 | 1 | 6 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.3 |
| Integration engineer | senior | · | 0.25 | 0.25 | 1.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.4 |
| ML engineer | senior | · | 1.5 | 1.5 | 9 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 2.1 |
| QA engineer | mid | · | 0.75 | 0.75 | 4.5 | Mon 15 Mar 2027 | Mon 22 Feb 2027 | 3 |
| **Team FTE** | | **1.5** | **6** | **6** | **39** | | | |

Phases: P1 Discovery (Mon 01 Mar 2027 to Fri 12 Mar 2027); P2 Build (Mon 15 Mar 2027 to Fri 09 Apr 2027); P3 Pilot (Mon 12 Apr 2027 to Fri 23 Apr 2027).

## Open questions for the client

- **Technology stack:** What main language and framework will be used for the assistant, backend and admin view? The SOW leaves this to Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Integration engineer)
- **Hosting platform:** Which hosting platform will the assistant run on? The SOW leaves this to Discovery. (blocks: Backend engineer, DevOps engineer, ML engineer)
- **Language model provider:** Which language model provider will be used for the assistant? The SOW leaves this to Discovery. (blocks: ML engineer, Backend engineer)
- **Employee channel:** Which channel will employees use to reach the assistant (for example Teams, Slack, web or intranet)? The Client chooses this during Discovery. (blocks: Integration engineer, Frontend engineer)
- **HR agent hand-off target:** Which system or tool do HR agents use to receive handed-off questions (for example a ticketing system or email)? (blocks: Integration engineer, Backend engineer)

## Workstreams found in the SOW

- **W1 HR policy question-answering assistant with citations** (ML engineer, L, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents
- **W2 Hand-off to HR agent on low confidence or request** (Backend engineer, M, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel availability** (Integration engineer, S, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.
- **W6 Pilot with the HR team** (QA engineer, S, P3) · clause 3  
  > M3: Pilot with the HR team signed off

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone control across Discovery, Build and Pilot** [MUST] · clause 4.1

Question: The Pellucid helpdesk assistant has three milestones: M1 channel, hosting and model choice agreed; M2 assistant answering in staging; M3 pilot with the HR team signed off. How would you track and report progress against each one, and what would make you call a milestone at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes generic status meetings and does not name M1, M2 or M3 or any exit condition for them. | Names the three milestones but gives no observable exit condition or no trigger for calling one at risk. | Names M1, M2 and M3, states one observable exit condition for each, and names a trigger for at-risk (for example a decision still open at the end of Discovery). | Meets three and also links each milestone to the phase that feeds it, names who signs off each one, and says what is escalated and to whom when one slips. |

**Closing the open decisions in Discovery** [MUST] · clause 4.1

Question: The SOW leaves the technology stack, hosting platform, language model provider, employee channel and HR hand-off target to Discovery. How would you run Discovery so all five are decided before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will decide as it goes and does not list the open decisions. | Lists some of the five decisions but gives no owner or deadline for them. | Lists all five, assigns an owner to each, sets a decision date inside Discovery and says what Build work waits on each. | Meets three and also says who at the Client must decide, what the team does if the Client has not decided by the deadline, and how decisions are recorded. |

**Managing the Client's channel decision as a dependency** [nice] · clause 2.4

Question: The Client chooses the employee channel during Discovery. What do you do if that choice is late and the integration work is already scheduled?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits for the Client without raising it or changing anything. | Raises it with the Client but proposes no interim plan. | Raises it with the Client by a stated date and names which integration work can proceed without the channel and which cannot. | Meets three and also states the effect on M2 in writing to the Client and offers options for the Client to choose from. |

**Reporting while the budget is not stated** [nice] · clause 4.1

Question: The plan has no budget figure and the team was sized at discovery. How would you report effort against plan without a budget to compare to?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a report is not possible without a budget. | Proposes tracking hours but only as a total. | Proposes reporting person-weeks per role against the staffing plan per phase and flags any variance to the plan. | Meets three and also says the missing budget is raised as an open input and that the plan's roles and numbers are not changed without approval. |

Red flags: Cannot name the three milestones or what ends each phase.; Treats the open decisions in Discovery as someone else's job.; Plans to change team size or roles on their own authority.; Hides or softens slippage instead of reporting it to the Client.

### Tech lead

**Running the Discovery technical decisions** [MUST] · clause 2.1

Question: For M1 the team must agree the channel, hosting and model choice for the Pellucid assistant. How would you evaluate the options and record the decision so Build can start?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Picks a preference without naming criteria. | Names criteria but ties none to the 140 HR policy documents, the hand-off or the admin view. | Names criteria tied to this project (answering from the 140 policy documents with citations, hand-off to an HR agent, HR admin upload), compares at least two options against them and writes down the decision and reasons. | Meets three and also says what evidence would reverse the decision and which workstreams change if it is reversed. |

**Boundary between the assistant and the hand-off** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident or the employee asks for a person. How would you define the boundary between the answering component and the hand-off component?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not separate the two components. | Separates them but does not say what information passes between them. | Names the signal that triggers hand-off, the two trigger conditions in the SOW and the information passed to the HR agent, and who owns each side. | Meets three and also describes how the boundary is tested on its own and what happens when the hand-off target is unavailable. |

**Reviewing answer quality and citations** [MUST] · clause 2.1

Question: How would you review the assistant's answers before they reach the HR pilot, given that every answer must cite the Client's policy documents?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says answers will be spot-checked by the team. | Proposes checking answers but not checking that the cited policy supports them. | Proposes a fixed set of HR questions with the expected policy source and checks that each answer cites a document that supports it. | Meets three and also includes questions with no answer in the documents and says the expected behaviour for them is a hand-off, not an invented answer. |

**Keeping four workstreams coherent** [nice] · clause 2.3

Question: The assistant, hand-off, HR admin view and channel are built by different engineers. How do you stop them drifting apart, especially when HR uploads a new policy version?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Relies on engineers talking to each other. | Names code review but not the interfaces between workstreams. | Names the interfaces between the four workstreams and states how a new policy upload reaches the assistant. | Meets three and also sets a review checkpoint before M2 and names who approves interface changes. |

Red flags: Names a specific technology as the answer before Discovery has decided.; Cannot say how answers are checked against the policy documents.; Leaves the interface between assistant and hand-off undefined.; Treats review of other engineers' work as optional.

### Backend engineer

**Hand-off triggers** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident or when the employee asks for a person. How would you implement both triggers so neither is missed?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Implements only one of the two triggers or does not distinguish them. | Names both triggers but gives no way to detect an employee asking for a person. | Names both triggers, says how each is detected, and says what the employee is told when hand-off happens. | Meets three and also handles an employee who asks for a person after a hand-off was declined, and records the reason for each hand-off. |

**Context passed to the HR agent** [MUST] · clause 2.2

Question: When a question is handed to an HR agent, what must the agent receive so the employee does not have to repeat themselves?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes only the last message. | Passes the conversation but not why the hand-off happened. | Passes the conversation, the reason for hand-off and the assistant's attempted answer with its cited policies, and says how it is delivered to the HR agent. | Meets three and also says how delivery failure is detected and retried so no handed-off question is lost. |

**Working with the hand-off target still undecided** [nice] · clause 2.2

Question: The system HR agents use to receive questions is not yet known. How do you start the hand-off work without it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits until the target is known. | Starts work but hard-wires an assumed target. | Defines a hand-off interface that hides the target and lists what must be confirmed with the Client. | Meets three and also provides a stand-in receiver for staging so M2 can be demonstrated. |

Red flags: Cannot explain what the HR agent receives.; Hard-wires an assumed hand-off target.; Ignores the case where the hand-off cannot be delivered.; Does not ask the Client which system HR agents use.

### Frontend engineer

**Unanswered-questions view for HR** [MUST] · clause 2.3

Question: HR needs to see the questions the assistant could not answer. What would the admin view show and how would HR act on it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Shows a raw list of messages with no structure. | Shows a list with the question text but no way to filter or see why it was unanswered. | Shows the question, when it was asked and why it was unanswered, with filtering, and says how HR marks one as dealt with. | Meets three and also groups repeated questions so HR can see which policy gaps matter most. |

**Policy version upload** [MUST] · clause 2.3

Question: HR uploads new versions of policy documents through the admin view. Describe the upload flow and what HR sees when it succeeds or fails.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file picker only. | Describes upload and success but no failure message and no sign of which version is current. | Describes selecting the policy, uploading a new version, showing which version is current, and clear messages for failure that tell HR what to do. | Meets three and also shows the previous version, requires confirmation before replacing, and shows when the assistant is using the new version. |

**Building before the channel and framework are decided** [nice] · clause 2.3

Question: The framework and the employee channel are not yet decided. What admin-view work can you start in Discovery and what must wait?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Cannot name any work that can start. | Names work that can start but not what depends on the decisions. | Names screens and flows that can be designed now and lists the decisions that block the rest. | Meets three and also produces a design HR can review before the decisions land. |

Red flags: Designs the admin view without talking to HR users.; Upload flow gives no indication of which version is live.; Assumes a framework before it is decided.; Treats error states as an afterthought.

### Integration engineer

**Channel recommendation for M1** [MUST] · clause 2.4

Question: The Client chooses the employee channel in Discovery. What information would you give them so they can choose, and what would you check about each option?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists channels without any comparison. | Compares channels on convenience only. | Compares options on how employees reach the assistant, how employees are identified, message limits and what is needed to deliver by the pilot. | Meets three and also gives a recommendation with the main risk of each option and what the Client must provide for it. |

**Delivering the assistant on the chosen channel** [MUST] · clause 2.4

Question: Once the channel is chosen, how would you make the assistant available to employees and show it works end to end for the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will connect it and test it. | Describes sending and receiving messages but no check from an employee's point of view. | Describes the message path from the employee to the assistant and back, handling of a failed delivery, and a check by a real employee account in staging. | Meets three and also describes monitoring so a channel outage is noticed before HR reports it. |

**Access and permissions on the channel** [nice] · clause 2.4

Question: What access or approvals will you need from the Client to put the assistant on their channel, and how do you ask for them early?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not identify any approvals needed. | Names approvals but not when they are needed. | Names the access needed, who at the Client provides it, and the date it is needed to hold M2. | Meets three and also names an alternative for staging if approval is late. |

Red flags: Chooses the channel without involving the Client.; Does not consider how employees are identified.; Has no plan for a failed message delivery.; Waits for approvals instead of requesting them early.

### ML engineer

**Answers grounded in the 140 policy documents with citations** [MUST] · clause 2.1

Question: The assistant must answer using the Client's 140 HR policy documents and cite them. How would you make sure each answer points to the right policy and section?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the model will be told to cite sources and does not describe how citations are checked. | Describes retrieving from the documents but gives no way to check that the cited text supports the answer. | Describes how documents are prepared so sections can be cited, how the answer links to the exact section, and how a citation that does not support the answer is detected. | Meets three and also handles two policies that conflict or overlap by showing both and flagging it. |

**Confidence and the hand-off threshold** [MUST] · clause 2.1

Question: The assistant must hand off to an HR agent when it is not confident. How would you measure confidence and choose the point where it hands off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses the model's own statement of confidence without checking it. | Proposes a threshold with no data to set it. | Proposes a confidence signal, sets the threshold using a set of HR questions with known answers, and reports how many wrong answers and unnecessary hand-offs result. | Meets three and also plans to adjust the threshold during the pilot using HR feedback and states how the change is checked. |

**Evaluation set for HR questions** [MUST] · clause 2.1

Question: How would you build the test set used to decide the assistant is ready for M2 and the HR pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses a few questions chosen by the engineer. | Builds a larger set but only with questions that have answers. | Builds questions across the policy documents with the expected policy cited, including questions that have no answer, and agrees them with HR. | Meets three and also keeps a section unseen during tuning to check for overfitting and tracks results between versions. |

**Handling updated policy versions** [nice] · clause 2.1

Question: HR will upload new policy versions. How do you make sure the assistant stops answering from an old version?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not consider old versions. | Says the documents will be reloaded without saying how old content is removed. | Describes replacing the old version's content and verifying with a question whose answer changed. | Meets three and also keeps the old version identifiable so a past answer can be traced to the version used. |

**Making the model provider decision** [nice] · clause 2.1

Question: The language model provider is decided in Discovery. What would you test before recommending one for the Pellucid assistant?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Recommends one based on reputation. | Names criteria such as cost but runs no test. | Runs the same HR evaluation questions on at least two options and compares citation accuracy, cost and response time. | Meets three and also states data-handling needs for employee questions and what would make them switch. |

Red flags: Cannot explain how a citation is verified.; Trusts model-reported confidence with no measurement.; Tests only on questions that have answers.; Names a provider before it is decided with the Client.

### QA engineer

**Pilot acceptance criteria for M3** [MUST] · clause 3

Question: M3 is a pilot with the HR team signed off. What acceptance criteria would you agree with HR before the pilot starts, and how would they be measured?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the pilot passes if HR is happy. | Lists criteria but none can be measured. | Lists measurable criteria for answer correctness, citations, hand-off and the admin view, agreed with HR before the pilot. | Meets three and also states what result means no sign-off and how the pilot continues after a failure. |

**Testing citations and answer correctness** [MUST] · clause 3

Question: How would you test that the assistant's answers are correct and cite the right policy documents before and during the pilot?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Asks a few questions and reads the answers. | Tests answers but does not open the cited policy to check it. | Uses a question set with expected policies, checks each cited section supports the answer and records a pass or fail. | Meets three and also includes questions with no answer and confirms the assistant hands off instead of guessing. |

**Testing hand-off and the admin view** [nice] · clause 3

Question: What test cases would you write for the hand-off to an HR agent and for HR seeing unanswered questions and uploading a policy?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests only the normal path. | Tests both hand-off triggers but not the admin view. | Tests both triggers, delivery to the HR agent, an unanswered question appearing in the admin view, and an upload changing the assistant's answer. | Meets three and also tests failures such as an undeliverable hand-off and an invalid upload. |

**Capturing pilot feedback from HR** [nice] · clause 3

Question: During the pilot, how do you capture and triage problems HR reports?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Collects feedback in conversation only. | Logs issues but without severity or owner. | Logs each issue with steps to reproduce, severity and owner, and reports the status to the delivery manager regularly. | Meets three and also relates each issue to an acceptance criterion and shows its effect on sign-off. |

Red flags: Accepts answers without opening the cited policy.; Has no criteria agreed with HR before the pilot starts.; Tests only the normal path and skips failure cases.; Does not record severity or owner for reported issues.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Reads the SOW, the staffing plan and the five open questions, and confirms the three milestones and their sign-off owners with the Client contact. | A one-page milestone list for M1, M2 and M3 with an owner for each, shared with the team. | W5 |
| End of week 1 | Fri 05 Mar 2027 | Runs Discovery decision sessions and assigns an owner and decision date to each of the five open decisions. | A decision log listing all five open questions with owner, date and status. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Gets the Client to decide or formally defer each open item and sets the reporting rhythm for person-weeks per role. | Decision log updated and a first status report issued to the Client against the staffing plan. | P1 |
| Day 30 | Tue 30 Mar 2027 | Runs the Build phase with a working risk list and has reported progress against M2 at least once. | Risk list with owners and a status report that states M2 progress and any slippage. | W5 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Reads the SOW clauses for all four engineering workstreams and lists technical questions for each open decision. | A question list covering stack, hosting, model provider, channel and hand-off target, shared with the delivery manager. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Defines the evaluation criteria for the M1 decisions, tied to the 140 policy documents, hand-off and admin upload. | A written criteria document reviewed by the delivery manager. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Records the M1 technical decisions with reasons and draws the interfaces between the assistant, hand-off, admin view and channel. | A decision record and an interface sketch approved by the Client contact and the team. | P1 |
| Day 30 | Tue 30 Mar 2027 | Has reviewed work from every engineer against the agreed interfaces and set a review checkpoint before M2. | Review notes for each workstream and a dated checkpoint on the plan. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the hand-off clause and the decision record, and confirms access to the project repository and staging. | Access confirmed in writing and a short note of what is still undecided for hand-off. | W2 |
| End of week 1 | Fri 19 Mar 2027 | Defines the hand-off interface that hides the target, with both triggers and the data sent to the HR agent. | An interface description reviewed by the tech lead. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Has a working stand-in receiver in staging and both triggers firing against it. | A demonstration to the tech lead showing a low-confidence hand-off and a request-for-a-person hand-off arriving with reason and conversation. | W2 |
| Day 30 | Tue 13 Apr 2027 | Hand-off handles delivery failure with retry and records the reason for each hand-off. | Test results showing a failed delivery retried and each hand-off logged with a reason. | W2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the admin view clause and the decision record, and confirms access to the repository and staging. | Access confirmed in writing and a list of admin view decisions still open. | W3 |
| End of week 1 | Fri 19 Mar 2027 | Agrees screens for unanswered questions and policy upload with an HR representative. | Reviewed screen designs with HR comments recorded. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Has the unanswered-questions list working in staging with the question, time and reason shown. | A demonstration to the tech lead using sample unanswered questions. | W3 |
| Day 30 | Tue 13 Apr 2027 | Policy upload works with current version shown, confirmation before replacing and clear failure messages. | Test runs of a successful upload and a failed upload, reviewed by the QA engineer. | W3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the channel clause and the Client's channel decision status, and lists the access needed from the Client. | An access request list with the Client contact for each item and the date it is needed. | W4 |
| End of week 1 | Fri 19 Mar 2027 | Sends the access requests and confirms how employees are identified on the chosen channel. | Requests logged with the Client and a written note on employee identification. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Sends and receives a test message between an employee account and the assistant in staging. | A recorded test showing the message path in both directions. | W4 |
| Day 30 | Tue 13 Apr 2027 | Failed delivery is handled and a channel outage alert is in place. | Test results for a failed delivery and a demonstrated alert reaching the team. | W4 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the answering clause, gets the 140 HR policy documents and confirms access to staging. | Document inventory showing count, titles and formats, and access confirmed in writing. | W1 |
| End of week 1 | Fri 19 Mar 2027 | Builds a first evaluation set with HR, including questions that have no answer, each with the expected policy cited. | The question set reviewed and signed off by an HR representative. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Prepares the documents so sections can be cited and runs the evaluation set on the options for the model decision. | A comparison of citation accuracy, cost and response time for at least two options. | W1 |
| Day 30 | Tue 13 Apr 2027 | Assistant answers with section-level citations in staging and has a measured hand-off threshold. | An evaluation report showing citation accuracy, wrong answers and unnecessary hand-offs at the chosen threshold. | W1 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Reads the SOW, the milestone M3 wording and the workstream clauses, and confirms access to staging. | Access confirmed and a list of what each workstream must demonstrate at pilot. | W6 |
| End of week 1 | Fri 19 Mar 2027 | Drafts measurable acceptance criteria for answers, citations, hand-off and the admin view. | A criteria document reviewed by the tech lead and delivery manager. | W6 |
| End of week 2 | Fri 26 Mar 2027 | Agrees the criteria with HR and writes test cases for both hand-off triggers, unanswered questions and policy upload. | HR sign-off on the criteria and a test case list linked to each criterion. | W6 |
| Day 30 | Tue 13 Apr 2027 | Runs the first test cycle in staging and logs each issue with steps, severity and owner. | A test report with pass or fail per case and an issue log shared with the delivery manager. | P2 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 4.5 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
