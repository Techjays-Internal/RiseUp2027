# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:43 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **173 person-weeks** against the SOW estimate of 147.5 (+17.3%).
- **Budget flag:** Plan is 17.3% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10.25 FTE** in P2.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 1.5 | 1 | 1 | · | 20 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5 |
| Data engineer | senior | · | 1.5 | 1.5 | · | 1.5 | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 6.2 |
| Frontend engineer | mid | · | 1 | 1 | 2 | · | 18 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | 1.5 | · | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1 |
| QA engineer | mid | · | 1.5 | 1.25 | 1.25 | 0.5 | 23 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Security engineer | senior | · | 0.25 | 0.25 | 0.25 | · | 4 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 7.2, 7.3 |
| **Team FTE** | | **3** | **10.25** | **9.5** | **9** | **5** | **173** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design and design system (supplied by Fernhill Studio) | UX designer | third party owned | 2.6 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| Configuration inside Epic | Integration engineer | client owned | 5.3 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Explanation-of-benefits PDF generation | Backend engineer | client owned | A.3 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service or tooling should the release pipelines use (for example GitHub Actions, AWS CodePipeline, or the Client's standard)? (blocks: DevOps engineer)
- **Monitoring tool:** Which monitoring and alerting tool should Orbitline set up and hand over to Tessaro Cloud (for example CloudWatch, Datadog, or the Client's standard)? (blocks: DevOps engineer)
- **Load testing:** Does the SOW require load or performance testing, and if so which tool and target volumes apply? (blocks: QA engineer)

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2, P4) · clause 2.1 · stack: React 18, TypeScript, Client document service REST endpoint  
  > A responsive web application (React 18, TypeScript) where members sign in
- **W2 Provider portal web application** (Frontend engineer, M, P3, P4) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > providers submit claims (CMS-1500 data set), attach documents, and track adjudication status
- **W3 Portal API backend service** (Backend engineer, M, P2, P3, P4) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, S, P2) · clause 2.4 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W6 Epic FHIR R4 integration layer (read and claim write-back with retry queue)** (Integration engineer, L, P2, P3, P4) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping
- **W7 Legacy claims history ETL migration (22M rows, two dress rehearsals, production load)** (Data engineer, L, P2, P3, P5) · clause 6.2 · stack: PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W8 Infrastructure as code, CI/CD pipelines and monitoring** (DevOps engineer, M, P1, P2, P3, P4, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W9 WCAG 2.2 AA accessibility testing and fixes** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT
- **W10 Penetration-test remediation and HIPAA security risk questionnaire** (Security engineer, S, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W11 Member-record view audit logging, 6-year retention and export** (Security engineer, S, P2, P3) · clause 7.3 · stack: PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W12 Delivery management and governance** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W13 Technical leadership, architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Plan and budget control** [MUST] · clause 4.1

Question: The ClaimsBridge staffing plan is 17.3% over the SOW estimate before kickoff. What do you do before kickoff, who do you talk to, and what do you put in front of them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will absorb the overrun or cut hours quietly, with no change request or option set. | Names a change request or scope trim but gives no options, no numbers and no owner for the decision. | Proposes presenting scope-trim options and a change request to the Client before kickoff, quantifies the effect per phase (P1 to P5), and names who decides. | Does everything in the 'three' answer and also says which workstreams could move without breaking a milestone (M1 to M5), and what each option does to risk. |

**Weekly status and SteerCo reporting** [MUST] · clause 4.1

Question: You own the weekly status and the SteerCo pack for ClaimsBridge. Walk through what goes in the pack in Build 1 (P2) when the member portal is heading for M2 in staging and one dependency is late.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a generic status list (done, doing, next) with no link to milestones or dependencies. | Links status to M2 but reports the late dependency without an owner, an impact or a needed decision. | Reports progress against M2, flags the late dependency with its owner, the impact on M2 and the decision needed from SteerCo. | Does everything in the 'three' answer and shows a forward view of the next milestone risks, with a trigger that would escalate each risk. |

**Managing Client and third-party dependencies** [MUST] · clause 7.2

Question: The Client's identity team configures Okta and an independent firm runs the penetration test. How do you plan around work you do not control so that M4 (UAT exit and security sign-off) is not put at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to wait for the Client or the firm to deliver and chase if late. | Lists the dependencies but has no needed-by points tied to phases or no named contact on each side. | Lists each dependency with an owner, a needed-by point tied to a phase, and a fallback or escalation path if it slips. | Does everything in the 'three' answer and also reserves remediation capacity for critical and high findings before M4 and says how it will be tracked. |

**Handling undecided tooling and test scope** [nice] · clause 6.3

Question: The CI/CD service, the monitoring tool and whether load testing is required are still open questions, and hosting passes to Tessaro Cloud after hypercare. How do you get these closed and keep devops and QA unblocked?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Does not treat them as open items, or lets the team pick tools on its own. | Agrees to ask the Client but sets no deadline and does not say who is blocked by each item. | Logs each as an open question with an owner and a needed-by date, names the devops and QA work each one blocks, and says what continues meanwhile. | Does everything in the 'three' answer and also states the handover consequence for Tessaro Cloud at M5 if the monitoring decision comes late. |

Red flags: Treats the budget overrun as the team's problem to absorb rather than a decision for the Client; Reports only green status and cannot name a risk or a needed decision; Plans on Client or third-party deliverables with no needed-by point; Agrees to extra scope (for example Epic configuration or design work) without a change request

### Tech lead

**Architecture decisions and sign-off** [MUST] · clause 4.2

Question: For M1 you must get the ClaimsBridge architecture signed off. Show how you would split responsibilities between the portal (FastAPI service with PostgreSQL 16 as system of record) and Epic, and what decisions you would record.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Gives a generic layered diagram without saying where data lives or who owns what. | States that PostgreSQL is the system of record but does not say how Epic data or write-backs relate to it. | States which data the portal owns and which it reads from Epic, names the integration boundary, and records at least two decisions with their reasons. | Does everything in the 'three' answer and also names the trade-offs and what would make the team revisit each decision. |

**Code review across the stack** [MUST] · clause 4.2

Question: You own code review on a team that writes React 18 with TypeScript and Python 3.12 with FastAPI. What do you check in every review, and what stops a merge?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes reviewing for style or readability only. | Lists correctness checks but does not tie them to this project (audit logging, accessibility, member data exposure). | Lists specific blocking checks for this project, such as audit logging on member-record views, error handling on integration calls and WCAG 2.2 AA basics, and says who reviews what. | Does everything in the 'three' answer and also describes how the review rules are kept consistent across the team and how review turnaround is kept short. |

**Integration risk ownership** [MUST] · clause A.1

Question: Orbitline owns the Epic FHIR R4 integration layer including claim write-back with a retry queue. As tech lead, what do you review in that design and what failure would you make the team test before M3?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the integration engineer will handle it and names nothing to review. | Names retries but not duplicate writes, partial failure or what the user sees. | Names duplicate write protection, behaviour when Epic is down, and what the provider sees on a failed submission, and asks for tests of each. | Does everything in the 'three' answer and also asks for a way to monitor the retry queue backlog and age in production. |

**Scope discipline on client-supplied components** [nice] · clause 4.2

Question: A stakeholder asks the team to generate the explanation-of-benefits PDF inside the portal. How do you respond as tech lead, given the Client already has a document service?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Agrees to build it, or refuses without saying why. | Says it is out of scope but offers no technical alternative. | Says the portal calls the Client's document service REST endpoint, cites the SOW boundary, and routes any change through the delivery manager. | Does everything in the 'three' answer and also describes how the portal handles that service being slow or unavailable. |

Red flags: Makes architecture decisions without recording them or the reasons; Accepts scope outside the SOW in a technical conversation without involving delivery management; Reviews only style, not behaviour or compliance requirements; Cannot say where the system of record is

### DevOps engineer

**Terraform for the Client's AWS account** [MUST] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront), Terraform

Question: You must codify ECS Fargate, RDS, S3 and CloudFront for ClaimsBridge in Terraform, inside the Client's AWS account, and hand it over at M5. How do you structure it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes creating resources by hand in the console or one large undivided Terraform file. | Describes Terraform modules but not environments, state handling or the Client's account boundary. | Describes modules per service, separate environments, remote state kept in the Client's account, and a handover that includes documentation. | Does everything in the 'three' answer and also covers drift detection and a handover check where Tessaro Cloud applies the code without help. |

**CI/CD pipeline design without a fixed tool** [MUST] · clause 6.3

Question: The CI/CD tool has not been chosen. Describe the release pipeline stages you would need for the React app and the FastAPI service, and which parts you can build before the choice is made.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a tool without describing stages, or refuses to start until the tool is chosen. | Lists build and deploy stages only, with no tests, approvals or rollback. | Lists build, test, deploy to staging, approval gate and rollback stages for both components, and names what is tool-independent. | Does everything in the 'three' answer and also says what you would ask the Client to decide about the tool and why. |

**Monitoring and alerting handover** [MUST] · clause 6.3

Question: Tessaro Cloud takes over hosting operations after hypercare. What monitoring and alerts do you set up for ClaimsBridge and what do you give Tessaro so they can run it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says monitoring will be added at the end or names no specific signals. | Names generic signals (CPU, memory) without service health or business flows. | Names signals for the API, database, and sign-in or integration failures, with alert thresholds and a runbook for each alert, handed to Tessaro Cloud. | Does everything in the 'three' answer and also describes a walkthrough with Tessaro during hypercare, with the alerts exercised. |

**Database hosting and rehearsal support** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The data team will run two migration dress rehearsals and a production load into PostgreSQL on RDS. What infrastructure do you provide to make those safe to run and repeat?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the data team manages its own database settings. | Mentions backups but not restore testing or environment parity. | Provides backups with a tested restore, a rehearsal environment matching production, and a rollback plan. | Does everything in the 'three' answer and also times the restore against the cutover window and shares the result. |

Red flags: Names a CI/CD or monitoring tool as decided when the Client has not decided; Builds infrastructure outside the Client's AWS account or outside code; Plans to run hosting operations after hypercare; Gives no handover artefacts for Tessaro Cloud

### Backend engineer

**FastAPI service on PostgreSQL 16** [MUST] · clause 2.3 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: Design the Portal API for ClaimsBridge in FastAPI with PostgreSQL 16 as the system of record. How do you separate data you own from data read from Epic, and how do you handle schema changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints with no data ownership or schema change approach. | Names tables and endpoints but does not say what is stored versus fetched from Epic. | States what is stored in PostgreSQL versus read from Epic, describes validation at the API boundary, and explains versioned schema changes. | Does everything in the 'three' answer and also covers how a failed deployment is rolled back with the schema in place. |

**Configurable claims status rules** [MUST] · clause 2.4 · tests Python 3.12, FastAPI, PostgreSQL 16

Question: You must map the Client's 61 internal adjudication codes to member-friendly status messages, configurable through an admin screen. How do you model and test it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the mapping in the code or does not mention codes without a message. | Stores the mapping in a table but has no handling for unmapped codes, history or access control. | Stores mappings as data, defines the behaviour for an unmapped code, controls who may edit, and tests all 61 codes. | Does everything in the 'three' answer and also records who changed a mapping and when, and allows rollback of a change. |

**Okta OIDC on the application side** [MUST] · clause 2.5 · tests Okta OIDC

Question: Members and providers sign in through the Client's Okta tenant using OIDC; the Client's identity team configures Okta. What do you configure on the application side and what do you need from the identity team?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes building a separate username and password store. | Describes the redirect and token exchange but not token validation or what to request from the identity team. | Describes the OIDC flow, validation of tokens in the API, mapping the identity to member or provider access, and lists the settings required from the identity team. | Does everything in the 'three' answer and also covers session expiry, sign-out and the behaviour when Okta is unreachable. |

**Running the API on AWS** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The API runs on ECS Fargate with RDS in the Client's AWS account. What do you build into the service so it is supportable there?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes only local development. | Mentions logs but not health checks, configuration or database connectivity. | Describes health checks, configuration from the environment, structured logs and database connection handling for RDS. | Does everything in the 'three' answer and also describes graceful shutdown and a performance limit tested before staging. |

Red flags: Builds explanation-of-benefits PDF generation in the portal; Stores credentials or a separate password store for sign-in; Hard-codes the adjudication code mapping; Does not consider unmapped adjudication codes

### Data engineer

**ETL design for 22M rows** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: Design the extract-transform-load jobs for the legacy claims history of 22M rows into PostgreSQL 16. How do you make a load repeatable across two dress rehearsals and the production load?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single one-off script run once. | Describes batches but not restart after failure or repeated runs. | Describes batched loads, restart from the failed batch without duplicates, and the same jobs for rehearsal and production. | Does everything in the 'three' answer and also measures throughput in rehearsal and uses it to size the cutover window. |

**Mapping, cleansing and reconciliation** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: Legacy data contains rows that do not map cleanly to the portal data model. How do you handle them, and how do you prove the load is complete and correct?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says bad rows will be dropped or fixed later. | Counts rows loaded versus extracted but does not handle rejects or check values. | Quarantines rejected rows with reasons, reports counts per category, and reconciles row counts and key totals against the source. | Does everything in the 'three' answer and also gets the business owner's decision on each reject category before the next rehearsal. |

**Dress rehearsal and production cutover** [MUST] · clause 6.2

Question: M3 requires the migration dress rehearsal to pass. What are your pass criteria, and what happens if the rehearsal fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Defines no pass criteria beyond 'it completes'. | Defines a completion and a row-count criterion but no time limit or fix cycle. | Defines criteria for completeness, correctness and duration, describes the fix-and-rerun cycle, and names who approves the pass. | Does everything in the 'three' answer and also prepares a rollback or hold decision point for the production load. |

**Bulk loading into PostgreSQL 16** [nice] · clause 6.2 · tests PostgreSQL 16

Question: How do you load 22M rows into PostgreSQL 16 without harming the system the portal reads from and keep the load fast?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Inserts row by row with no consideration of indexes or locks. | Uses batches but does not address indexes, constraints or impact on other users. | Uses a bulk load approach, decides when to create indexes and constraints, and schedules to avoid affecting the portal. | Does everything in the 'three' answer and also compares the load approaches using measurements from rehearsal data. |

Red flags: Cannot explain how a failed load is restarted without duplicates; Proposes dropping rejected rows silently; No reconciliation step between source and target; Treats the dress rehearsal as optional

### Frontend engineer

**React 18 and TypeScript member portal** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: Describe how you would structure the ClaimsBridge member portal in React 18 and TypeScript for sign-in, claim status and coverage, and make it responsive and accessible to WCAG 2.2 AA.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes pages and styling without types, data handling or accessibility. | Describes components and types but accessibility is only mentioned in general terms. | Describes typed API data, loading and error states, responsive layout and specific accessibility practices such as labels, focus order and keyboard use. | Does everything in the 'three' answer and also describes how accessibility is checked in development before QA's screen-reader passes. |

**Provider claim submission with the CMS-1500 data set** [MUST] · clause 2.2 · tests React 18, TypeScript, CMS-1500 data set

Question: Providers submit claims using the CMS-1500 data set, attach documents and track adjudication status. How do you build the submission form and handle validation and errors?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a single long form with no validation. | Validates required fields but not CMS-1500 rules, attachments or server errors. | Validates fields on the client and from server responses, handles attachment failures, saves progress, and shows adjudication status after submission. | Does everything in the 'three' answer and also covers a failed write-back, so the provider sees a clear state and can retry safely. |

**Calling the Client document service** [MUST] · clause A.3 · tests Client document service REST endpoint

Question: The member portal shows explanation-of-benefits documents, and the Client's document service REST endpoint produces them. How do you build the member experience when that endpoint is slow or fails?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to generate the document in the browser or does not handle failure. | Calls the endpoint but shows a blank or generic error on failure. | Calls the endpoint through the portal API, shows loading and a clear error with retry, and does not build PDF generation. | Does everything in the 'three' answer and also covers timeouts, large documents and what is logged without exposing member data. |

Red flags: Builds PDF generation in the browser or portal; Treats accessibility as QA's job only; Has no loading or error states for API calls; Stores member data in the browser beyond what the session needs

### Integration engineer

**Epic FHIR R4 resource reads** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: The portal reads Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit through the Epic FHIR R4 API. How do you design the reads so the portal shows correct data to a member?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes calling the API directly from the screens with no resource-level thinking. | Names the resources but not how they relate (for example Claim to ClaimResponse) or what is cached. | Names how the five resources relate, which are read on demand and which are stored, and how missing or partial resources are shown. | Does everything in the 'three' answer and also explains how stale data is detected and how the member is told. |

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: Orbitline must authenticate to Epic with SMART Backend Services. Walk through how the service obtains and uses access, and what you need from the Client's Epic team.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a shared username and password or a long-lived static token. | Describes a token request but not signed client assertions, token expiry or key handling. | Describes the signed-assertion token request, caching and renewal before expiry, secure key storage, and lists what the Epic team must supply. | Does everything in the 'three' answer and also covers key rotation and behaviour when a token request is refused. |

**Paging, retry and claim write-back** [MUST] · clause A.1 · tests Epic FHIR R4 API, SMART Backend Services authentication

Question: A provider submits a claim, and the write-back to Epic fails halfway. How do your paging, retry and retry queue behave, and how do you avoid duplicate claims in Epic?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries in a loop until it works, with no limit or duplicate check. | Retries with a limit but has no queue, no duplicate protection or no status for the provider. | Uses a retry queue with backoff and a limit, an idempotency key to prevent duplicates, a failed state visible to the provider, and pages through large result sets. | Does everything in the 'three' answer and also alerts on queue age and describes manual recovery for items that exhaust retries. |

**Mapping to the portal data model** [nice] · clause A.1 · tests Epic FHIR R4 API

Question: Epic returns FHIR resources, and the portal has its own data model. How do you map between them and keep the mapping testable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes the FHIR responses through unchanged to the portal. | Writes the mapping in code but with no tests or handling for unexpected values. | Keeps the mapping in one place, tests it with sample resources including missing fields, and logs unmapped values. | Does everything in the 'three' answer and also reports mapping coverage so gaps are found before the portal shows wrong data. |

Red flags: Offers to configure settings inside Epic instead of asking the Client's Epic team; Retries claim writes with no duplicate protection; Stores keys or secrets in code; Has no behaviour defined for Epic being unavailable

### QA engineer

**WCAG 2.2 Level AA test approach** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. Describe your test approach using automated tools and manual checks, and what you report.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says to run one automated scan and report the score. | Runs automated scans and a manual check but does not say which criteria are manual or how results are recorded. | Splits criteria between automated checks and manual checks, covers keyboard use, focus, contrast and form labels, and logs each failure against a criterion with a severity. | Does everything in the 'three' answer and also tracks failures by criterion across builds and uses the trend to decide what blocks UAT. |

**Screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: Before UAT you must run manual screen-reader passes with NVDA and VoiceOver on the member portal. Which journeys do you test and what counts as a failure?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a screen-reader pass is the same as the automated scan. | Names the screen readers but not the journeys or what counts as a failure. | Names the journeys (sign-in, claim status, coverage), states what each must announce, and records failures separately for NVDA and VoiceOver. | Does everything in the 'three' answer and also re-tests each fix on both screen readers and records the result. |

**Working with developers on fixes** [nice] · clause 2.7

Question: Orbitline fixes accessibility failures found in testing. How do you write up a failure so a developer can fix it, and how do you confirm the fix?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reports 'page not accessible' with no steps or criterion. | Gives steps but no criterion, screen reader or expected result. | Gives steps, the WCAG criterion, the tool or screen reader used, the expected behaviour and a re-test result. | Does everything in the 'three' answer and also proposes a regression check so the same failure does not return. |

**Handling unconfirmed test scope** [nice] · clause 2.7

Question: The SOW does not say whether load or performance testing is required, and that is an open question with the Client. What do you plan and what do you ask?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts load testing on assumed numbers or ignores the question. | Raises the question but does not say what it blocks or what continues meanwhile. | Records the question with an owner, says what depends on the answer, and continues the accessibility testing that is in scope. | Does everything in the 'three' answer and also lists what you would need (target volumes, tool, environment) if the answer is yes. |

Red flags: Treats an automated scan as proof of WCAG 2.2 AA conformance; Skips manual screen-reader passes before UAT; Reports failures without the criterion or steps to reproduce; Plans load testing as in scope before the Client confirms it

### Security engineer

**Audit logging of member-record views** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Every member-record view in ClaimsBridge must be logged, retained for 6 years and be exportable for compliance review, with PostgreSQL 16 as the system of record. What do you log and how do you design storage and export?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Logs only sign-ins or writes to a general application log. | Logs views but omits who, which member, when or the access path, or has no retention or export plan. | Logs who viewed which member record and when for every view path, keeps entries tamper-resistant for 6 years, and provides an export a compliance reviewer can use. | Does everything in the 'three' answer and also plans storage growth over 6 years and tests that a view without a log entry is impossible. |

**Penetration-test triage and remediation** [MUST] · clause 7.2

Question: An independent firm runs the penetration test in the UAT and hardening phase, and Orbitline must remediate all critical and high findings before M4. How do you triage and track them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says findings will be fixed if time allows. | Fixes critical findings but has no process for high findings, ownership or retest. | Triages each finding by severity, assigns an owner, fixes all critical and high findings before M4, and gets each fix retested. | Does everything in the 'three' answer and also records an accepted-risk decision for lower findings, with the Client's approval. |

**HIPAA security risk questionnaire** [nice] · clause 7.2

Question: You must complete the HIPAA security risk questionnaire for ClaimsBridge. Where do you get the answers and how do you make sure they are true?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers from memory or copies a previous project's answers. | Collects answers from the team but does not check them against the system or the Client's responsibilities. | Takes answers from named owners, checks them against the built system and logs, and marks items that belong to the Client or Tessaro Cloud. | Does everything in the 'three' answer and also lists open gaps with owners and dates before M4. |

Red flags: Offers to run the independent penetration test themselves; Logs member views without the identity of the viewer; Treats high findings as optional; Answers the questionnaire without evidence from the system

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW and the staffing plan and can state the five milestones M1 to M5 and the budget variance. | A one-page summary posted to the team channel that the tech lead confirms is accurate. | W12 |
| End of week 1 | Fri 15 Jan 2027 | Open questions on CI/CD service, monitoring tool and load testing are logged with owners and needed-by points, and the budget overrun options are drafted. | A risks and open-questions log shared with the Client sponsor, and a draft change request or scope-trim options document. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Weekly status format and SteerCo pack template agreed with the Client sponsor. | The first weekly status issued in the agreed format and acknowledged by the sponsor. | W12 |
| Day 30 | Tue 09 Feb 2027 | M1 (backlog and architecture signed off) is achieved and Build 1 is running to plan. | Signed M1 record and a SteerCo pack showing progress against M2 with named dependencies. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW and can explain the system of record, the Epic integration boundary and the excluded items. | Walks the delivery manager through a one-page architecture summary and the exclusion list. | W13 |
| End of week 1 | Fri 15 Jan 2027 | Draft architecture and decision log produced for the portal, the Epic integration and the data migration. | Decision log with at least two recorded decisions and reasons, reviewed by the delivery manager. | P1 |
| End of week 2 | Fri 22 Jan 2027 | Code review rules, definition of done and blocking checks agreed with the team. | A written review checklist that includes audit logging, accessibility and integration error handling, accepted by each developer. | W13 |
| Day 30 | Tue 09 Feb 2027 | Architecture signed off for M1 and the first reviewed merges are completed in Build 1. | Signed M1 record and merged pull requests each carrying a review against the checklist. | P2 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has access to the Client's AWS account through the agreed route and has read the infrastructure and handover clauses. | Confirmed sign-in to the AWS account and a note listing the handover obligations to Tessaro Cloud. | W8 |
| End of week 1 | Fri 15 Jan 2027 | Terraform repository structure and environment plan drafted, and the CI/CD and monitoring tool questions escalated. | A repository with module layout and a plan reviewed by the tech lead, and the two questions logged with the delivery manager. | P1 |
| End of week 2 | Fri 22 Jan 2027 | A first environment is provisioned from code in the Client's AWS account for ECS Fargate, RDS, S3 and CloudFront. | A successful Terraform apply from a clean checkout, reviewed by the tech lead. | W8 |
| Day 30 | Tue 09 Feb 2027 | A release pipeline with build, test, staging deploy, approval and rollback stages runs for both application components. | A recorded pipeline run that deploys a build to staging and a recorded rollback. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has a working local environment and has read the API, status rules and sign-in clauses. | The service starts locally against a local database and the engineer lists what the API stores versus reads from Epic. | W3 |
| End of week 1 | Fri 29 Jan 2027 | The first API endpoint is merged with validation and a database schema change. | A merged pull request reviewed by the tech lead that includes tests and a schema change. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Application-side sign-in design is agreed and the list of required settings is sent to the Client's identity team. | A written request to the identity team and a design note accepted by the tech lead. | W5 |
| Day 30 | Tue 23 Feb 2027 | The status rules module stores mappings as data and handles unmapped codes. | Passing tests that cover all 61 adjudication codes and an unmapped code case. | W4 |

### Data engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has access to the legacy data extract and the target database design, and can state the 22M-row scope. | Confirmed read access and a note of source tables, row counts and owners. | W7 |
| End of week 1 | Fri 29 Jan 2027 | Source-to-target mapping draft covers the main legacy tables with known gaps listed. | A mapping document reviewed with the backend engineer and the business data owner. | W7 |
| End of week 2 | Fri 05 Feb 2027 | A first ETL job loads a sample batch with rejects quarantined and counts reconciled. | A run report showing extracted, loaded and rejected counts that reconcile to the source. | W7 |
| Day 30 | Tue 23 Feb 2027 | The ETL is restartable and the plan for two dress rehearsals and pass criteria is written. | A demonstrated restart after a forced failure with no duplicates, and pass criteria approved by the delivery manager. | P2 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has a working local environment and access to the supplied designs from Fernhill Studio. | The member portal shell runs locally and the engineer confirms the design files open. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Sign-in screen and claim status screen are built against a stubbed API with loading and error states. | A merged pull request reviewed by the tech lead and a demo of both states. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Accessibility checks are running in development and the document-service call design is agreed. | A check that runs on pull requests and a design note showing the call goes through the portal API. | W1 |
| Day 30 | Tue 23 Feb 2027 | Member claim and coverage views work against the real API in staging. | A demo in staging and no open accessibility failures from the development checks. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the Epic integration clauses and the list of what the Client's Epic team provides. | A written list of required Epic details and credentials sent to the delivery manager. | W6 |
| End of week 1 | Fri 29 Jan 2027 | Integration design drafted covering authentication, paging, retry queue and mapping. | A design note with the retry and duplicate protection approach, reviewed by the tech lead. | P1 |
| End of week 2 | Fri 05 Feb 2027 | SMART Backend Services authentication works against the Epic test environment. | A recorded successful token request and one successful read of a Patient resource. | W6 |
| Day 30 | Tue 23 Feb 2027 | Reads for Coverage, Claim, ClaimResponse and ExplanationOfBenefit are mapped to the portal data model with tests. | Passing mapping tests with sample resources including missing fields, merged after review. | P2 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the accessibility clause and the milestones, and has access to the test environment. | Confirmed access and a note of the milestone dates and the screen readers required. | W9 |
| End of week 1 | Fri 29 Jan 2027 | Test plan drafted for WCAG 2.2 AA with the automated and manual split, and the load testing question logged. | A test plan reviewed by the tech lead and the question logged with the delivery manager. | W9 |
| End of week 2 | Fri 05 Feb 2027 | Automated accessibility checks run on the first built screens and failures are logged by criterion. | A first report with each failure tied to a WCAG criterion and a severity. | W9 |
| Day 30 | Tue 23 Feb 2027 | First manual screen-reader pass with NVDA and VoiceOver completed on sign-in. | A pass record per screen reader with failures logged and assigned to developers. | P2 |

### Security engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the audit logging, penetration test and questionnaire clauses. | A note stating the 6-year retention rule, the export requirement and the milestone for remediation. | W11 |
| End of week 1 | Fri 29 Jan 2027 | Audit log requirements defined, covering who, which member record, when and every view path. | A requirements note accepted by the tech lead and the backend engineer. | W11 |
| End of week 2 | Fri 05 Feb 2027 | Audit log design including storage, retention and export is agreed. | A design note reviewed by the tech lead and a test case that fails when a view is not logged. | P2 |
| Day 30 | Tue 23 Feb 2027 | Penetration-test remediation process and questionnaire evidence plan are written. | A written triage process with owners and a questionnaire evidence list, both reviewed by the delivery manager. | W10 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
