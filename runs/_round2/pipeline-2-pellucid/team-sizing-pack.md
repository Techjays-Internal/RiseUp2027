# Team-sizing pack: Pellucid People Helpdesk Assistant

SOW `sow-pellucid-helpdesk` · project start Mon 01 Mar 2027 · generated 2026-12-17 12:35 · model `sonnet`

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

- **Technology stack:** What main programming language and framework will be used? The SOW says the technology stack will be decided in Discovery. (blocks: Backend engineer, Frontend engineer, ML engineer, Integration engineer)
- **Hosting:** Which hosting platform will the assistant run on? The SOW says hosting will be decided in Discovery. (blocks: Backend engineer, DevOps engineer)
- **Language model provider:** Which language model provider will be used? The SOW says the model provider will be decided in Discovery. (blocks: ML engineer, Backend engineer)
- **Employee channel:** Which channel will employees use to reach the assistant? The Client chooses this during Discovery. (blocks: Integration engineer, Frontend engineer)

## Workstreams found in the SOW

- **W1 HR policy question-answering assistant with citations** (ML engineer, M, P2, P3) · clause 2.1  
  > An assistant that answers employee questions using the Client's 140 HR policy documents, with a citation to the policy for every answer.
- **W2 Hand-off to an HR agent** (Backend engineer, S, P2, P3) · clause 2.2  
  > Hand-off to an HR agent when the assistant is not confident or the employee asks for a person.
- **W3 HR admin view for unanswered questions and policy uploads** (Frontend engineer, M, P2, P3) · clause 2.3  
  > An admin view where HR can see unanswered questions and upload new policy versions.
- **W4 Employee channel availability** (Integration engineer, S, P2, P3) · clause 2.4  
  > The assistant will be available to employees on the channel the Client chooses during discovery.
- **W5 Project management** (Delivery manager, S, P1, P2, P3) · clause 4.1  
  > Orbitline provides a project manager and an engineering team sized at discovery.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Driving Discovery decisions to milestone M1** [MUST] · clause 4.1

Question: The Pellucid SOW leaves channel, hosting and model provider to be decided in Discovery, and M1 is 'Channel, hosting and model choice agreed'. How would you run Discovery so all three decisions are made and recorded before Build starts?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not name the three decisions or an owner for each; describes general status meetings only. | Names channel, hosting and model choice but gives no owner, no decision deadline or no record of the outcome. | Names all three decisions, assigns the Client or a team member as owner of each, sets a decision date inside Discovery and says the agreed choice is written down and confirmed with the Client before M1 is marked done. | Does everything in three and also says what happens if a decision slips: which Build work can still start, which cannot, and how the cost to the plan is shown to the Client. |

**Managing open questions and blocked roles** [MUST] · clause 4.1

Question: Four questions are open: technology stack, hosting, model provider and employee channel. Several engineers are blocked by them. How would you track these and keep the team productive until they are answered?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team should wait for answers, or gives no tracking method. | Keeps a list of the open questions but does not link each to the roles it blocks or to a due date. | Keeps a log where each question has an owner, a due date and the roles it blocks, and names at least one piece of work per blocked role that can proceed without the answer. | Does everything in three and also sets a rule for escalation when a due date passes, and states which role start dates or interviews would need to be revisited if an answer arrives late. |

**Milestone reporting for M1, M2 and M3 with a ramping team** [nice] · clause 4.1

Question: The team grows from a small Discovery group to a larger Build and Pilot team, and the project ends with an HR team sign-off at M3. How would you report progress to the Client at each milestone?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic weekly email with no link to M1, M2 or M3. | Names the three milestones but reports activity done rather than whether the milestone criterion is met. | Reports against each milestone's stated criterion (choices agreed, assistant answering in staging, HR team sign-off) and names who on the Client side confirms it. | Does everything in three and also describes how the report shows risks to the next milestone and what the Client must decide or supply to avoid them. |

Red flags: Proposes to assume a technology, hosting platform, model provider or channel instead of getting the Client's decision.; Cannot say who signs off M3 on the Client side.; Treats open questions as engineers' problems rather than something the delivery manager tracks.

### Tech lead

**Framing the Discovery technical decisions** [MUST] · clause 2.1

Question: The Pellucid assistant must answer from 140 HR policy documents with a citation on every answer, but the technology stack, hosting and model provider are not yet chosen. What criteria would you bring to Discovery so the Client can decide, and how would you keep your design neutral until they do?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a preferred technology without criteria, or says the decision can be made later in Build. | Lists criteria such as cost or familiarity but none tied to this project's needs (citations, hand-off, 140 documents, chosen channel). | Gives criteria tied to the project, including how well each option supports a citation on every answer and the hand-off to an HR agent, and names a design boundary that keeps provider and hosting choices replaceable until M1. | Does everything in three and also says what evidence from Discovery (a test on sample policy questions, for example) would change the recommendation and who must approve it. |

**Guarding the boundary between assistant and HR agent** [MUST] · clause 2.2

Question: The SOW requires hand-off to an HR agent when the assistant is not confident or the employee asks for a person. How would you make sure the ML work and the hand-off work agree on what 'not confident' means?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats hand-off as a separate feature with no link to the assistant's confidence. | Says the two engineers should talk but does not name a shared definition or test. | Defines a single written rule for when the assistant hands off, states what information passes to the agent, and has both engineers test the rule against the same sample questions. | Does everything in three and also names how the rule is tuned after the pilot using the unanswered questions HR sees in the admin view. |

**Reviewing policy upload and versioning risk** [nice] · clause 2.3

Question: HR can upload new policy versions in the admin view. What can go wrong with the assistant's citations when a policy changes, and what would you require in the design review?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not connect policy uploads to citations. | Notes that old answers may be out of date but proposes no check. | Names that citations must point to the current policy version, and requires a defined behaviour when a cited policy is replaced or removed. | Does everything in three and also requires a check, run on upload, that the assistant's answers for sample questions still cite the right policy. |

Red flags: Chooses technology, hosting or model provider before Discovery is complete.; Cannot explain how the design guarantees a citation for every answer.; Dismisses open questions as details to settle during Build.

### Backend engineer

**Hand-off trigger design** [MUST] · clause 2.2

Question: The assistant must hand off to an HR agent when it is not confident or when the employee asks for a person. How would you detect each of those two cases and decide to hand off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Handles only one of the two cases, or says the agent link is always shown. | Handles both cases but gives no way to decide 'not confident' or to recognise a request for a person beyond a fixed phrase. | Treats the two triggers separately, uses a confidence signal from the assistant with a stated threshold for the first, a clear employee request path for the second, and states how both are tested. | Does everything in three and also says how the threshold is reviewed after the pilot and how an employee who is wrongly handed off or wrongly not handed off is spotted. |

**Hand-off context and failure handling** [MUST] · clause 2.2

Question: When an employee is handed off to an HR agent, what must the agent receive, and what does the employee see if no agent can take the conversation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes only the final message, or does not say what the employee sees. | Passes the conversation but does not say what happens when no agent is available. | Passes the question, the assistant's answer attempt and its cited policy, and tells the employee clearly what happens next when no agent is available, with the unhandled case recorded. | Does everything in three and also says how an employee avoids repeating themselves and how handed-off cases show in the unanswered-questions view for HR. |

**Working while hosting and model provider are undecided** [nice] · clause 2.2

Question: Hosting and the model provider are decided in Discovery and affect your work. What would you build or prepare before they are decided?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says no work can start until both are decided. | Names some preparation but does not separate what depends on the decisions from what does not. | Separates hand-off rules and data from the parts that depend on hosting or the model provider, and keeps those parts behind a boundary that can change. | Does everything in three and also lists the specific questions to bring to Discovery about hosting and the provider that affect hand-off. |

Red flags: Assumes a specific hosting platform or model provider.; Has no plan for when no HR agent is available.; Cannot say how an employee asking for a person is recognised.

### Frontend engineer

**Unanswered-questions view for HR** [MUST] · clause 2.3

Question: HR needs an admin view of unanswered questions. What would the view show, and how would an HR person use it to improve the assistant's coverage of the 140 policy documents?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a raw list of questions with no way to act on it. | Shows questions with time and employee, but no grouping, status or link to a policy. | Shows each unanswered question with its date and status, lets HR filter or group repeated questions, and links the question to the policy that is missing or unclear. | Does everything in three and also describes how HR confirms the gap is closed after uploading a policy, and checks the design with an HR user before Build ends. |

**Policy version upload flow** [MUST] · clause 2.3

Question: HR uploads new versions of policies in the admin view. Walk through the upload flow, including what HR sees when a file is wrong or replaces an existing policy.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a file picker only. | Covers upload and a success message but not errors or replacing an existing policy. | Covers file errors with a clear message, shows which policy and version is being replaced and asks HR to confirm, and shows the upload result. | Does everything in three and also shows version history for each policy and says what HR sees about whether the assistant is using the new version. |

**Building without a chosen channel or framework** [nice] · clause 2.3

Question: The employee channel and the technology stack are not yet decided. How does that affect the admin view and what would you do before they are decided?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the admin view cannot be started. | Says the admin view is independent but gives no reason or plan. | Explains the admin view is for HR rather than employees so it does not depend on the channel, and lists what can be designed or prototyped before the stack is chosen. | Does everything in three and also names which stack decision would change the work and how the design would be kept portable. |

Red flags: Designs for employees in the chat channel rather than for HR admin users.; Ignores what happens when an upload fails or overwrites a policy.; Names a framework or language the Client has not chosen.

### Integration engineer

**Informing the channel decision in Discovery** [MUST] · clause 2.4

Question: The Client chooses the employee channel during Discovery. What would you ask or check about the Client's candidate channels so the choice is workable for the Pellucid assistant?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Asks only which channel employees like. | Asks about the channel's popularity or cost but not about how the assistant would connect to it. | Asks how employees are identified in the channel, whether it supports the citations and hand-off the assistant needs, what access the Client must grant and who owns it. | Does everything in three and also gives a recommendation with the risks of each candidate channel and the time to get access. |

**Making the assistant available to employees** [MUST] · clause 2.4

Question: Once the channel is chosen, how would you make the assistant available to employees and confirm in staging that an employee message reaches the assistant and the answer with its citation comes back?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says it will be 'connected' without steps or a check. | Describes sending messages one way only, or tests only with the team's own accounts. | Describes the message path both ways, shows the citation in the reply, names how access for employees is controlled, and tests the path end to end in staging. | Does everything in three and also names how failures are noticed and what the employee sees when the assistant is unreachable. |

**Keeping integration channel-neutral until chosen** [nice] · clause 2.4

Question: Until the Client picks the channel, what would you do so the choice does not cause rework?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Waits for the decision. | Says to design generically but names nothing specific. | Defines the messages the assistant sends and receives separately from any one channel, so only the channel connection is built after the decision. | Does everything in three and also names which channel differences (message length, formatting, identity) would still need handling. |

Red flags: Picks a channel for the Client.; Tests only with internal accounts and not with an employee-like user.; Does not ask who gives access to the channel.

### ML engineer

**Citation for every answer** [MUST] · clause 2.1

Question: The assistant must answer employee questions from the Client's 140 HR policy documents with a citation to the policy for every answer. How would you make sure every answer carries a correct citation?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the assistant will 'mention the source' with no way to check it. | Attaches a source to each answer but does not check that the answer is supported by the cited policy. | Ties each answer to specific passages of the cited policy, refuses to give an answer with no supporting policy, and checks citations on a set of sample questions. | Does everything in three and also measures how often the cited policy does not support the answer and uses that to improve it before the pilot. |

**Answer or decline when not confident** [MUST] · clause 2.1

Question: A question is only partly covered by the 140 policies. How should the assistant behave, and what signal does it give so that a hand-off to an HR agent can be triggered downstream?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers anyway from general knowledge. | Declines with a generic message but gives no signal that a hand-off could use. | Declines or hedges when policy support is weak, outputs a confidence signal that the hand-off can read, and records the question as unanswered for HR. | Does everything in three and also describes how the signal is checked against sample questions with known answers and adjusted after the pilot. |

**Evaluating answers against the HR policies** [MUST] · clause 2.1

Question: Before the assistant is shown to the HR team at M2 and M3, how would you decide it answers the 140 policies well enough?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to try some questions by hand. | Builds a list of questions but has no expected answers or pass rule. | Builds a question set with expected policy and answer from the 140 policies, sets a pass rule agreed with HR and runs it on each change. | Does everything in three and also includes questions that should be declined and policy versions that changed, and reports results to HR at the pilot. |

**Model choice criteria for Discovery** [nice] · clause 2.1

Question: The language model provider is chosen in Discovery. What would you compare, and how, to help that choice for this assistant?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Recommends a provider by reputation. | Lists general criteria such as cost and speed without testing them. | Compares options on the same sample of HR policy questions, looking at answer accuracy, citation behaviour and cost, and presents the results. | Does everything in three and also raises data handling of employee questions and the effect of the choice on hosting. |

Red flags: Allows answers without a citation.; Names a model provider before the Client has chosen one.; Evaluates only by impression, with no sample questions and expected answers.

### QA engineer

**Testing citations on every answer** [MUST] · clause 2.1

Question: The SOW requires a citation to the policy for every answer, from 140 HR policy documents. How would you test this, and what would count as a failure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Checks that a citation appears and nothing more. | Checks that a citation appears and exists, but not that it supports the answer. | Defines failures as a missing citation, a citation to the wrong policy or one that does not support the answer, and tests them on a sample set covering many of the policies. | Does everything in three and also tests questions with no policy answer, outdated policy versions and wording that differs from the policy. |

**Testing hand-off to an HR agent** [MUST] · clause 2.2

Question: How would you test the hand-off when the assistant is not confident or the employee asks for a person?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests one trigger only. | Tests both triggers on the expected path only. | Tests both triggers, checks the agent receives the question and context, and tests the case where no agent is available. | Does everything in three and also tests triggers phrased in several ways and borderline questions, and records the false hand-off and missed hand-off rates. |

**Testing the admin view and policy upload** [nice] · clause 2.3

Question: What cases would you test in the HR admin view for unanswered questions and policy uploads?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Tests that the pages open. | Tests the expected upload and list view only. | Tests that unanswered questions appear, an upload of a new policy version works, a bad file gives a clear message, and the assistant cites the new version afterwards. | Does everything in three and also tests replacing a version, and what HR sees after a failed upload. |

**Channel availability and milestone acceptance** [nice] · clause 2.4

Question: M2 is 'Assistant answering in staging' and M3 is the HR team's pilot sign-off. What evidence would you provide that the assistant is available on the chosen channel and ready for each milestone?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says testing is done without evidence. | Reports pass counts without saying what was tested. | Reports results by requirement (citations, hand-off, admin view, chosen channel) for staging at M2 and for the pilot at M3, with each failed case listed and its status. | Does everything in three and also shows which requirements were not tested and why, and what the HR team must confirm before M3 sign-off. |

Red flags: Reports a pass without listing what was tested.; Tests citations only for presence, not for whether they support the answer.; Skips the case where no HR agent is available.

## Onboarding milestones

### Delivery manager (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and has the Client sponsor and the HR team contact named as the people who confirm M1, M2 and M3. | A one-page contact and sign-off list exists and the Client sponsor has replied confirming it. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has an open-questions log for technology stack, hosting, model provider and employee channel, each with an owner, a due date inside Discovery and the roles it blocks. | The log is shared with the team and the Client, and every one of the four questions has an owner and a due date filled in. | W5 |
| End of week 2 | Fri 12 Mar 2027 | Has run a decision session with the Client on channel, hosting and model choice and recorded the result. | A written decision record for each of the three choices exists, with the Client's written confirmation, or a logged reason and escalation for any that is still open. | P1 |
| Day 30 | Tue 30 Mar 2027 | Is reporting to the Client against the M2 criterion, 'Assistant answering in staging', and has the M3 sign-off owner confirmed. | A progress report listing M2 criterion status, risks to M3 and Client decisions needed has been sent, and the M3 sign-off owner is named in it. | P2 |

### Tech lead (starts Mon 01 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 01 Mar 2027 | Has read the SOW and the open-questions log and has listed the technical decisions Discovery must settle. | A written list of the technology, hosting and model provider decisions exists, each with the criteria that will be used to choose. | P1 |
| End of week 1 | Fri 05 Mar 2027 | Has a design boundary drafted that keeps provider, hosting and channel replaceable and shows where citations and hand-off fit. | A design sketch is reviewed with the delivery manager and states where each undecided choice plugs in. | P1 |
| End of week 2 | Fri 12 Mar 2027 | Has presented a recommendation with criteria and evidence from a trial on sample policy questions to the Client for M1. | A recommendation document exists, and the Client's decision on it is recorded in the decision log. | P1 |
| Day 30 | Tue 30 Mar 2027 | Has an agreed shared rule for when the assistant hands off to an HR agent and the engineers on the assistant and hand-off work are testing against it. | The written hand-off rule is in the repository and both engineers have run it against the same sample questions, with results recorded. | P2 |

### Backend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has the decision record from Discovery, access to the project workspace and the hand-off requirement from SOW clause 2.2. | Workspace access is confirmed by the tech lead, and the engineer has restated the two hand-off triggers in writing. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has a written hand-off design covering both triggers, what the agent receives and what the employee sees if no agent is available. | The design is reviewed and approved by the tech lead, with a stated confidence threshold agreed with the ML engineer. | W2 |
| End of week 2 | Fri 26 Mar 2027 | Has a first working hand-off in staging for the request-a-person trigger and the not-confident trigger. | A demonstration shows both triggers passing the question and cited policy to an HR agent, and the no-agent-available case recorded. | W2 |
| Day 30 | Tue 13 Apr 2027 | Has the hand-off tested by the QA engineer, with defects fixed or logged. | A QA test report for hand-off exists with no open blocking defects, ready for the pilot. | W2 |

### Frontend engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has the decision record from Discovery, access to the project workspace and an HR contact for design questions. | Workspace access is confirmed by the tech lead and the HR contact has acknowledged the introduction. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has screen designs for the unanswered-questions view and the policy upload flow, including file errors and replacing an existing policy. | The designs are reviewed by an HR user, and the feedback is recorded with changes noted. | W3 |
| End of week 2 | Fri 26 Mar 2027 | Has a working admin view in staging that lists unanswered questions with date and status and accepts a policy file upload. | A demonstration shows a recorded unanswered question appearing in the view and an uploaded file being accepted or rejected with a clear message. | W3 |
| Day 30 | Tue 13 Apr 2027 | Has the admin view tested by the QA engineer and used by HR during the pilot, with defects fixed or logged. | A QA test report for the admin view exists and an HR user has completed an upload on their own. | W3 |

### Integration engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has the Client's chosen channel from the decision record and the name of the Client person who grants access to it. | The channel and the access owner are written in the decision log, and an access request has been sent. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has a message design that separates what the assistant sends and receives from the chosen channel, covering how employees are identified and how citations appear in replies. | The design is reviewed and approved by the tech lead and lists channel limits on message length and formatting. | W4 |
| End of week 2 | Fri 26 Mar 2027 | Has a message passing from an employee-like test account to the assistant and the answer with its citation returning on the chosen channel in staging. | A recorded test shows the message and cited answer end to end, using an account that is not a team member's own. | W4 |
| Day 30 | Tue 13 Apr 2027 | Has the channel available for the HR team pilot, with failure monitoring and a message for when the assistant is unreachable. | The HR team has sent real questions through the channel and the QA engineer's report on channel availability shows no open blocking defects. | W4 |

### ML engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has the 140 HR policy documents, the decision record from Discovery and the citation requirement from SOW clause 2.1. | The tech lead confirms that the policy set is accessible and the engineer has restated the citation rule in writing. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has a question set drawn from the 140 policies, each with the expected policy and answer, and a pass rule agreed with HR. | The question set is stored in the repository and the HR contact has confirmed the pass rule in writing. | W1 |
| End of week 2 | Fri 26 Mar 2027 | Has a first assistant answering sample questions with a citation to the policy, declining when policy support is weak and giving a confidence signal. | A run of the question set shows each answer with its citation, the declined cases listed and the pass rule result reported. | W1 |
| Day 30 | Tue 13 Apr 2027 | Has the assistant ready for the HR team pilot, with citation accuracy measured and improved from the first run. | A results report compares the first and latest runs of the question set and lists answers whose cited policy did not support them. | W1 |

### QA engineer (starts Mon 15 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 15 Mar 2027 | Has read the SOW requirements and the milestones M2 and M3, and has a list of what must be tested for citations, hand-off, the admin view and the chosen channel. | A requirement-to-test list exists and the tech lead has confirmed it covers every SOW requirement. | P2 |
| End of week 1 | Fri 19 Mar 2027 | Has a test plan with pass and fail rules, including a missing, wrong or unsupported citation as a failure, and a staging environment to test in. | The test plan is reviewed by the tech lead and staging access is confirmed. | P2 |
| End of week 2 | Fri 26 Mar 2027 | Has run the first tests on the assistant in staging and reported defects with steps to reproduce them. | A first test report lists each requirement tested, the result and a defect for each failure, shared with the engineers. | P2 |
| Day 30 | Tue 13 Apr 2027 | Has a milestone evidence report by requirement for M2 and has prepared the same report format for the pilot sign-off at M3. | The M2 report was given to the delivery manager listing untested items and open defects, and the M3 report template is agreed with the HR team contact. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 0.5 FTE (delivery team peak 3.0 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
