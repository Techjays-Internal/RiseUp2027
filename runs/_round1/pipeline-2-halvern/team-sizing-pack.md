# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:26 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **147.5 person-weeks** against the SOW estimate of 147.5 (+0%).
- Peak: **9.25 FTE** in P2.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | · | · | 1 | 12 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 2.25 | 1 | · | · | 24 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.5 | 1.5 | · | · | 21 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1 |
| QA engineer | mid | · | 1.25 | 1.25 | 1 | 0.5 | 20.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Security engineer | senior | · | 0.25 | · | 1 | · | 4 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 7.2, 7.3 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| **Team FTE** | | **3** | **9.25** | **8.25** | **4** | **5** | **147.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design services (supplied by Fernhill Studio) | UX designer | third party owned | 2.6 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | out of scope | 6.5 |
| Configuration inside Epic | Integration engineer | client owned | 5.3 |
| Explanation-of-benefits PDF generation (Client's document service) | Backend engineer | client owned | A.3 |
| Independent penetration test execution | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare (Tessaro Cloud) | DevOps engineer | third party owned | 6.3 |

## Workstreams found in the SOW

- **W1 Member portal** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18, TypeScript  
  > members sign in, view claims, download explanation-of-benefits PDFs, and see deductible and out-of-pocket progress
- **W2 Provider portal** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18, TypeScript, CMS-1500 data set  
  > providers submit claims (CMS-1500 data set), attach documents, and track adjudication status
- **W3 Portal API** (Backend engineer, M, P2, P3) · clause 2.3 · stack: Python 3.12, FastAPI, PostgreSQL 16  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2) · clause 2.4 · stack: Python 3.12, FastAPI  
  > maps the Client's 61 internal adjudication codes to member-friendly status messages and next steps
- **W5 Identity: application-side Okta OIDC sign-in** (Backend engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W6 Accessibility testing and fixes (WCAG 2.2 AA)** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen-reader testing  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT
- **W7 Epic FHIR integration layer** (Integration engineer, L, P2, P3) · clause A.1 · stack: Epic FHIR R4 API, SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping
- **W8 Legacy claims history ETL and migration** (Data engineer, L, P3, P5) · clause 6.2 · stack: PostgreSQL 16, AS/400 fixed-width export files  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W9 Infrastructure as code, CI/CD and monitoring** (DevOps engineer, M, P1, P2, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform, CI/CD pipelines and monitoring  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W10 Penetration-test remediation and HIPAA security risk questionnaire** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W11 Audit logging of member-record views (6-year retention, exportable)** (Security engineer, S, P2) · clause 7.3  
  > Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.
- **W12 Delivery management** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W13 Technical leadership** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone-driven plan control** [MUST] · clause 4.1

Question: Halfway through Build 1 the Client's identity team has not yet configured Okta for the portal, and M2 (member portal feature-complete in staging) is at risk. Walk me through your next 48 hours: what you check, who you talk to, and what changes in the plan and in the SteerCo message.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would escalate or 'keep chasing' without naming the affected task or milestone, and gives no owner or date. | Names M2 as at risk and says they would escalate to the Client, but does not check schedule float or propose a way to keep other work moving. | Names the Okta-dependent sign-in work (W5) and M2, checks float on the plan, obtains a dated written commitment from the Client identity team, logs the risk with an owner, and tells the SteerCo. | Does everything in three and also proposes a workaround that keeps the team building (for example developing against a stand-in sign-in), sets a trigger date for re-planning, and states the scope or resourcing trade-off they would offer if the date is missed. |

**Weekly status and SteerCo reporting** [MUST] · clause 4.1

Question: You own the weekly status and the SteerCo pack for a 5,900-hour engagement whose staffing peaks in Build 1. What goes into the pack each week, how do you report hours burned against forecast, and what specific evidence would move a milestone from green to amber?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes status as 'on track' or 'off track' without naming any measure, milestone or source of evidence. | Lists some content (progress, risks) but does not include hours burned against budget or a forecast to the next milestone. | Names hours burned against budget, forecast to the next milestone (M1 to M5), top risks with owners and decisions needed from the Client, and gives a concrete amber trigger such as a milestone-critical task slipping with no float. | Does everything in three and also explains how they separate Orbitline-caused from Client-caused delay in the pack, and says how they would pre-brief the Client sponsor before an amber is published. |

**Staged ramp-up of the team** [nice] · clause 4.1

Question: Most engineers start at Build 1, but the data engineer only joins at Build 2 and the security engineer is part-time in Build 1. How do you make sure each person is productive in their first two weeks and that nothing is lost when they join late?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says people will 'get up to speed' on their own and names no onboarding material or check. | Mentions an introduction or kickoff for late joiners but names no deliverable or check that shows they are ready. | Describes a per-role first-two-weeks outcome with evidence (for example access confirmed, environment running, first reviewed change), and names who hands over context to late joiners. | Does everything in three and also describes how they pull forward early decisions that affect the late joiner (for example the AS/400 sample files for the data engineer) so those people can start on day one. |

**Go-live, hypercare and handover control** [nice] · clause 4.1

Question: M5 covers go-live, hypercare exit, and the handover of Terraform, CI/CD pipelines and monitoring to the Client. How do you plan the last two phases so that handover is complete and not squeezed into the final days?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Mentions handover as an end-of-project task with no plan, owner or acceptance condition. | Schedules a handover meeting before M5 but names no artefacts or acceptance criteria. | Lists the handover artefacts (infrastructure code, pipelines, monitoring and alert runbooks), names the Client recipient who accepts them, and schedules a rehearsal before go-live. | Does everything in three and also defines hypercare exit criteria (for example no open critical or high defects and stable monitoring) and gets them agreed with the Client before go-live. |

Red flags: Describes status only as 'on track' without naming a milestone, owner or date.; Treats Client-owned dependencies (for example Okta configuration) as someone else's problem and does not track them in the plan.; Cannot say how a slipping milestone would be shown to the SteerCo before it is missed.; Quotes plan or budget figures that are not the ones in the SOW and does not check them.

### Tech lead

**Architecture decisions for M1 sign-off** [MUST] · clause 4.2

Question: For M1 the architecture must be signed off: a React 18 and TypeScript frontend, a Python 3.12 FastAPI service, PostgreSQL 16 as the system of record, deployed on AWS ECS Fargate in the Client's own AWS account. Which decisions do you record, what trade-offs do you note for each, and who signs them off?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes the architecture as a diagram only, with no decisions, alternatives or sign-off named. | Lists the major components and some decisions but gives no trade-offs and does not name who signs off. | Records decisions per component (frontend, API, database, hosting, sign-in, integration) with at least one rejected alternative and reason each, states constraints from the SOW (Client's AWS account, PostgreSQL as system of record), and names the Client approver. | Does everything in three and also marks which decisions are costly to reverse, sets the points at which each will be revisited, and links each decision to a milestone. |

**Code review standards across the stack** [MUST] · clause 4.2

Question: A pull request adds audit logging of member-record views to the Portal API. Tests pass. What do you check before approving, and what would make you ask for changes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would read the code for style and approve if tests pass. | Checks correctness and test coverage but does not check the specific requirement (every view logged, 6-year retention, exportable). | Checks that every member-record view path is logged, that the log cannot be skipped by an error path, that no sensitive claim content is written into the log, and that retention and export are covered by tests or a documented plan. | Does everything in three and also names how they would stop the same class of omission recurring (for example a shared access layer or a review checklist item) and who else must review it (the security engineer). |

**Owning Epic integration design risk** [nice] · clause A.1

Question: Orbitline owns the Epic FHIR R4 integration layer, including SMART Backend Services authentication, paging, retry and mapping. How do you structure the design so that member-portal work in Build 1 is not blocked by integration unknowns?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the portal team will wait for the integration layer or 'work it out later'. | Proposes some form of stand-in data but does not define the boundary between portal and integration layer. | Defines a stable internal data model as the boundary, lets portal work proceed against it, and names which of the five FHIR resources feed it. | Does everything in three and also names the integration risks to retire first (authentication, paging volumes, mapping gaps) and when each must be proven. |

**Technical sequencing for Build 2 and M3** [nice] · clause 4.2

Question: M3 needs the provider portal feature-complete and the migration dress rehearsal passed. Which technical dependencies between the provider portal, the Portal API and the legacy claims history load do you sequence, and what do you decide up front?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names the two deliverables but no dependency between them. | Names a dependency (for example data model) but gives no order or decision point. | Names that the provider claim data (CMS-1500 data set) and history tables must share a settled PostgreSQL schema before the load and the provider forms are built, and gives the order of work. | Does everything in three and also names a fallback if the rehearsal fails (what is rerun, who decides) and the review that locks the schema. |

Red flags: Gives architecture opinions without stating the trade-off or the alternative rejected.; Treats code review as a style check and does not look at requirements such as audit logging or access control.; Cannot say which decisions are made by Orbitline and which are owned by the Client (for example the Client's AWS account and the Client's Okta tenant).; Proposes technologies outside those in the SOW without being asked.

### DevOps engineer

**AWS environment layout in the Client's account** [MUST] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: The system runs on ECS Fargate, RDS, S3 and CloudFront in the Client's AWS account. How would you lay out staging and production, which service does what for this portal, and what do you need from the Client before provisioning anything?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names AWS in general terms but cannot say what each of the four services does for this portal. | Says Fargate runs the API, RDS hosts the database and S3 with CloudFront serves the frontend, but does not separate staging and production or list Client prerequisites. | Explains each service's role, separates staging and production, places the database away from public access, and lists what the Client must grant (account access, permissions, approvals) before work starts. | Does everything in three and also names how costs are tagged per environment, how access is limited to what Orbitline needs, and how the layout will be transferred to the Client's operators. |

**Terraform infrastructure as code that can be handed over** [MUST] · clause 6.3 · tests Terraform, CI/CD pipelines and monitoring

Question: You will write the Terraform that the Client must be able to run after M5. How do you organise modules, state and change review so the Client's team can take it over without you?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will write Terraform files and does not mention state, modules or review. | Mentions modules or remote state but not both, and does not say how changes are reviewed or applied. | Describes reusable modules per environment, shared state with locking, changes reviewed from a plan output before apply, and documentation for the Client. | Does everything in three and also describes how drift is detected, how secrets are kept out of the code, and includes a handover walkthrough in which the Client applies a change itself. |

**CI/CD pipeline design with gates and rollback** [MUST] · clause 6.3 · tests Terraform, CI/CD pipelines and monitoring

Question: A change to the Portal API must reach staging during Build 1 and production at go-live. Describe the pipeline stages, the checks that must pass, how a failed deployment is rolled back, and who approves a production release.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes 'build and deploy' without stages or checks. | Lists build, test and deploy stages but no approval step and no rollback. | Lists build, automated test, deploy to staging, an approval before production, and a rollback to the previous version that is tested before go-live. | Does everything in three and also describes database change handling for PostgreSQL 16 in the pipeline and how deployment history is kept for audit. |

**Monitoring and alerting for hypercare** [nice] · clause 6.3 · tests Terraform, CI/CD pipelines and monitoring

Question: During hypercare which alerts do you set so you learn about a failing member sign-in, a failing claims data load or a slow claims page before members report it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would 'monitor everything' with no named signal or threshold. | Names generic signals (CPU, memory) but none tied to sign-in, claims data load or claims page response. | Names signals for sign-in failures, API error rate and latency, and load-job failure, each with a threshold and a named responder. | Does everything in three and also describes how alerts are tested before go-live and how noisy alerts are tuned during hypercare. |

**Handover at M5** [nice] · clause 6.3 · tests Terraform, CI/CD pipelines and monitoring

Question: What exactly do you hand over at M5 for infrastructure as code, pipelines and monitoring, and how will the Client's team show they can operate each one?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will 'document everything' with no list. | Lists the three artefacts but not how acceptance is shown. | Lists infrastructure code, pipeline definitions, monitoring dashboards and alert runbooks, and sets an acceptance check for each performed by the Client. | Does everything in three and also schedules the walkthrough before go-live and records open gaps with an owner. |

Red flags: Cannot explain why the infrastructure is in the Client's AWS account and what that changes for access and approvals.; Writes infrastructure by hand in a console and cannot reproduce it from code.; No rollback plan for a failed production deployment.; Plans alerts without naming who responds.

### Backend engineer

**Portal API design in FastAPI on Python 3.12** [MUST] · clause 2.3 · tests Python 3.12, FastAPI

Question: Design the Portal API endpoints that let a signed-in member view claims and see deductible and out-of-pocket progress, in FastAPI on Python 3.12. How do you structure validation, error responses, and the way each request is limited to the member's own records?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes endpoints as 'get claims' without request or response shapes, validation or access rules. | Defines endpoints and typed request or response models but does not say how a member is limited to their own records or how errors are returned. | Defines typed request and response models, consistent error responses, and enforces the member's identity from the validated sign-in token on every query, not from a client-supplied id. | Does everything in three and also covers paging of claim lists, versioning of the API, and tests that prove one member cannot read another member's claim. |

**PostgreSQL 16 as the system of record** [MUST] · clause 2.3 · tests PostgreSQL 16

Question: PostgreSQL 16 is the system of record and will hold both live portal data and migrated claims history. How do you design the schema, constraints, indexes and schema changes so the data stays consistent and member claim lists stay fast?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would create tables as needed and add indexes if slow. | Describes tables and keys but not constraints, indexes tied to real queries or how changes are applied. | Describes keys and constraints, names the main member-claims queries and the indexes that serve them, and applies schema changes through versioned changes reviewed before release. | Does everything in three and also explains how live and migrated records are distinguished, how to check query plans before release, and how changes avoid long locks. |

**Claims status rules module and admin screen** [MUST] · clause 2.4 · tests Python 3.12, FastAPI

Question: The Client has 61 internal adjudication codes that must map to member-friendly status messages and next steps, with an admin screen. How do you model the mapping so the Client can change a message without a deployment, what happens when an unmapped code arrives, and how do you test all 61?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Proposes a long conditional in code with no admin change path or test strategy. | Stores the mapping as data but does not say what happens with an unmapped code or how all 61 are tested. | Stores code, message and next step as data editable through the admin screen with change tracking, returns a safe default message and raises an alert for an unmapped code, and has a test that checks all 61 codes have a mapping. | Does everything in three and also restricts who can edit messages, separates draft from published messages, and describes how a wording change is reviewed before members see it. |

**Application-side Okta OIDC sign-in** [nice] · clause 2.5 · tests Okta OIDC

Question: Orbitline configures the application side and the Client's identity team configures Okta. For member and provider sign-in with OIDC, what do you validate in the API and what do you ask the identity team to provide?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says 'use Okta login' with no detail on what the API validates. | Describes redirecting to Okta and receiving a token but not what is checked on the token. | Names token checks (issuer, audience, signature, expiry), how a member differs from a provider in the token, and lists what is needed from the identity team (client registration, redirect addresses, claims). | Does everything in three and also covers session expiry and sign-out behaviour and how a sign-in failure is shown to the user and logged. |

Red flags: Takes the member id from the request body or a query parameter instead of the validated sign-in token.; Hard-codes the 61 status messages so a wording change needs a deployment.; Cannot explain how PostgreSQL schema changes are applied in staging and production.; Plans to build or change Okta configuration rather than the application side only.

### Frontend engineer

**Member portal in React 18 and TypeScript** [MUST] · clause 2.1 · tests React 18, TypeScript

Question: Build the member claims list and the deductible and out-of-pocket progress view in React 18 with TypeScript. How do you type the data from the Portal API, structure state, and handle loading, empty and error states?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes components only and uses loose types or no types for API data. | Types the API data but does not describe loading, empty or error states. | Defines types for claim and progress data shared with the API contract, describes distinct loading, empty and error states, and says where data fetching and state live. | Does everything in three and also explains how API contract changes are caught at build time and how the responsive layout was checked at small and large widths. |

**Provider claim submission with the CMS-1500 data set** [MUST] · clause 2.2 · tests React 18, TypeScript, CMS-1500 data set

Question: Providers submit claims using the CMS-1500 data set, attach documents and track adjudication status. How do you structure the submission form in React and TypeScript, validate it, and handle a failed document upload or a rejected submission?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes one long form with validation only after submit. | Splits the form into sections with field validation but does not handle upload failure or a rejected submission. | Splits the CMS-1500 fields into sections, validates per field and per section, preserves entered data on a failed upload or rejection, and shows the adjudication status with a clear message. | Does everything in three and also describes saving a draft, field-level errors returned by the API mapped to form fields, and keyboard-only completion of the form. |

**Accessible, responsive implementation for the member portal** [nice] · clause 2.1

Question: The member portal must meet WCAG 2.2 Level AA and be responsive. How do you build the claims table and the sign-in flow so they pass, and what do you check before handing a screen to the QA engineer?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says accessibility will be checked later by QA. | Mentions labels and contrast but does not cover keyboard use or focus. | Builds with semantic elements, a visible and logical focus order, labelled form controls and a table that reads correctly by row and column, and checks keyboard-only use before handover. | Does everything in three and also addresses WCAG 2.2 additions such as target size and focus not hidden by other content, and shows checks in review notes. |

Red flags: Uses untyped data from the API in TypeScript code and relies on casts.; Treats WCAG 2.2 AA as a QA-only concern.; Loses a provider's entered claim data when an upload fails.; Builds layouts that only work at desktop width for a responsive requirement.

### Integration engineer

**Mapping Epic FHIR R4 resources to the portal data model** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: You must map Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit from Epic's FHIR R4 API to the portal data model. Which resources feed the member claim list and the adjudication status, how are they linked, and what do you do when a field is missing or differs from what you expected?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will 'pull the claims' and map fields without naming how the resources relate. | Names the resources but not the references that link them (for example a ClaimResponse to its Claim, an ExplanationOfBenefit to its patient and claim). | Describes the links between the five resources, which feed the claim list and status, and a rule for missing or unexpected fields (default, reject or flag) that is logged. | Does everything in three and also keeps the mapping in a documented, tested table, and describes how a change in Epic's response is detected before it reaches members. |

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: Explain how your integration layer authenticates to Epic using SMART Backend Services: what is sent, what you receive, where the key is kept, and how you handle an expired token mid-run.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a username and password or a static API key. | Names the client credentials approach but cannot describe the signed assertion or the registered public key. | Describes the system-to-system token request with a signed assertion, the registered public key, requested scopes, token lifetime, safe storage of the private key, and fetching a new token when the old one expires. | Does everything in three and also covers key rotation without downtime, caching a token across requests, and what is logged without exposing secrets. |

**Paging and retry behaviour** [MUST] · clause A.1 · tests Epic FHIR R4 API

Question: A paged search for a member's claims fails midway with a rate-limit response, and later with a server error. How do you make sure the portal gets a complete result without duplicates and without overloading Epic?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would retry the request. | Follows the next-page links but retries without limit or delay. | Follows next-page links until none remain, retries only safe requests with increasing delay and a limit, resumes from the failed page, and shows a clear partial-failure outcome to the API. | Does everything in three and also honours any wait time Epic returns, prevents duplicate records on a resumed run, and tracks success and failure counts for monitoring. |

**Stable contract with the Portal API** [nice] · clause A.1

Question: The Portal API team needs a stable data model even though Epic responses vary. Where do you put the boundary between your integration layer and the Portal API, and what happens when the integration layer is unavailable?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Passes Epic responses straight through to the API. | Defines a model but not what the API does when Epic is unavailable. | Defines a versioned internal model as the only interface, hides Epic response differences behind it, and defines the error the API gets when Epic is down. | Does everything in three and also describes contract tests run by both teams and how a model change is agreed before it is built. |

Red flags: Treats Epic configuration as part of the job; that belongs to the Client's Epic team.; Stores authentication keys in source code or logs tokens.; Retries without delay or limit.; Cannot say which FHIR resource carries adjudication status versus the original claim.

### QA engineer

**WCAG 2.2 Level AA conformance for the member portal** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. Pick three success criteria that matter most for the claims list, the sign-in page and the deductible progress indicator, and say how you test each and what a pass and fail looks like.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names WCAG in general terms and cannot name specific criteria. | Names criteria from older WCAG versions (for example contrast, text alternatives) but gives no test steps or pass and fail result. | Names three criteria matched to the three screens, gives test steps for each, and states the observable pass and fail result. | Does everything in three and also includes at least one criterion new in WCAG 2.2 (for example target size, focus not obscured, accessible authentication) and says how it is tested. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen-reader testing

Question: Describe a manual screen-reader pass on the member claims list using NVDA and VoiceOver: what tasks you run, what you listen for, how the two tools can differ, and what you record when you find a problem.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would 'turn on the screen reader and look around'. | Runs a pass on one screen reader only, or runs both without defined tasks. | Defines tasks (sign in, find a claim, read its status, move through the table), runs them in both NVDA and VoiceOver, and records the tool, steps, what was announced and what was expected. | Does everything in three and also explains differences in how the two announce tables, form errors or dynamic updates, and keeps a list of known differences for retests. |

**Automated accessibility checks and their limits** [nice] · clause 2.7 · tests WCAG 2.2 Level AA

Question: Automated tools find only part of WCAG issues. What do you run automatically for the member portal, what do they miss, and how do you cover the gap before UAT?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says automated tools are enough. | Says automated tools miss some issues but does not name which. | Names categories automated checks cover (missing labels, contrast, structure) and categories they cannot judge (meaningful link text, reading order, announcement of changes), and covers the gap with manual checks. | Does everything in three and also describes running automated checks as part of the pipeline and tracking the count of open issues across builds. |

**Defect triage and fixes before UAT** [nice] · clause 2.7

Question: You find 40 accessibility issues in Build 2 with UAT approaching. How do you classify them, get them fixed, and prove they are fixed before UAT?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would send the list to developers. | Sorts issues by screen but not by user impact. | Classifies by impact on completing a task (blocks, hinders, minor), agrees fix order with the frontend engineer, retests each fix with the tool that found it, and reports open counts. | Does everything in three and also adds regression checks for fixed issues and agrees an exit rule for UAT start. |

Red flags: Says automated tools alone demonstrate WCAG conformance.; Tests with only one screen reader.; Records defects without the steps, the tool used and the expected result.; Applies the WCAG requirement to areas the SOW does not require without checking the scope.

### Security engineer

**Audit logging of member-record views** [MUST] · clause 7.3

Question: Every member-record view must be logged, retained for 6 years, and exportable for compliance review. Define what each log entry holds, how you prevent tampering and gaps, how the export works, and how you keep claim details out of the log itself.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will log 'access' to the system without defining the entry or retention. | Defines who, what and when for an entry but does not cover retention, export or tampering. | Defines the entry (who viewed, whose record, when, from where), logs every view path including failures, stores logs so that normal users cannot alter them for 6 years, and defines an export that compliance reviewers can run. | Does everything in three and also describes a check that detects gaps in the log, access limited to named reviewers, and an export tested with a realistic volume. |

**Triage and remediation of penetration test findings** [MUST] · clause 7.2

Question: The independent firm delivers a findings report during UAT and hardening, and all critical and high findings must be remediated before M4. How do you triage, assign, verify and report on findings in a two-phase window?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they will fix the findings as they come. | Sorts findings by severity but does not assign owners or define how fixes are verified. | Confirms severity, assigns each critical and high finding an owner and due date before M4, verifies each fix with a retest and evidence, and reports status to the delivery manager. | Does everything in three and also prepares in advance (a triage routine, named developers, pre-checked likely issue types), and records accepted lower findings with a reason. |

**HIPAA security risk questionnaire** [nice] · clause 7.2

Question: The Client sends a HIPAA security risk questionnaire about the ClaimsBridge portal. How do you answer it accurately and what evidence do you collect from the project?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers with general statements about taking security seriously. | Answers each question but without pointing to evidence. | Answers each question from the actual design, links each answer to evidence (audit logging, sign-in, access controls, findings and fixes), and flags questions that cannot be answered yet. | Does everything in three and also gets answers reviewed by the tech lead and records any commitments made so the team can deliver them. |

Red flags: Logs only successful views and not failed or denied attempts.; Writes claim content or personal data into the audit log.; Cannot say what a critical or high finding means for the M4 exit.; Plans to run the penetration test themselves instead of triaging the independent firm's findings.

### Data engineer

**Parsing AS/400 fixed-width export files** [MUST] · clause 6.2 · tests AS/400 fixed-width export files

Question: The legacy claims history comes as fixed-width export files from the Client's AS/400 claims system. How do you build a parser you can trust: what do you need in the layout specification, and how do you handle character encoding, signed numbers, date formats, short or damaged records and header or trailer lines?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would split lines by position and load them. | Uses a layout spec but does not cover encoding, number or date formats or damaged records. | Works from a written layout (field positions, lengths, types), handles encoding, signed numbers and date formats, writes rejected records with a reason to a file, and checks counts against any trailer. | Does everything in three and also validates the layout against sample files before the full run and detects a layout change between files. |

**Map, cleanse and load into PostgreSQL 16** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: Describe how you map, cleanse and load the legacy history into PostgreSQL 16: where the data lands first, what cleansing rules you apply, and how you keep legacy records consistent with the portal's live data.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would load data straight into the live tables. | Uses a staging area but cleansing rules are not defined or recorded. | Loads into a staging area, applies written cleansing and mapping rules with each change logged, loads into portal tables under PostgreSQL constraints, and reports rows read, rejected and loaded. | Does everything in three and also marks the source of each record, keeps keys from the legacy system for traceability, and agrees the rules with the Client's data owner. |

**Migration dress rehearsal and reconciliation** [MUST] · clause 6.2 · tests AS/400 fixed-width export files, PostgreSQL 16

Question: M3 requires the migration dress rehearsal to pass. What are your pass criteria, how do you reconcile the loaded PostgreSQL data against the AS/400 files, and how do you handle a rejected record?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the rehearsal passes if the job finishes without errors. | Compares total row counts only. | Defines pass criteria in advance: row counts per file, totals of key values, a sample of records compared by hand, a rejected-record threshold with each reject explained, and a run time within the cutover window. | Does everything in three and also gets the Client to sign the criteria beforehand, and reruns the full rehearsal after any rule change. |

**Re-runnable loads for go-live** [nice] · clause 6.2 · tests PostgreSQL 16

Question: If the final load for go-live fails halfway, how do you recover without duplicate or missing records and without taking a long time?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says they would start again manually. | Says the job can be re-run but not how duplicates are avoided. | Makes the load safe to repeat (keys that prevent duplicates, or a clean restart per batch), records batch progress, and states how to resume from the failed batch. | Does everything in three and also documents the recovery steps and has tested a deliberate mid-load failure in the rehearsal. |

Red flags: Loads legacy data directly into live tables without a staging area.; Drops rejected records without recording the reason.; Defines rehearsal pass criteria only after seeing the results.; Cannot describe a fixed-width layout specification.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has the SOW, the five phases and milestones M1 to M5 as the plan baseline, and has met the tech lead and the Client sponsor. | A baseline milestone list with named owners is saved in the project folder and shared with the tech lead. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Weekly status cadence and risk log are running and the kickoff has taken place. | First weekly status issued to the Client and a risk log with owners and next actions. | W12 |
| End of week 2 | Fri 22 Jan 2027 | Backlog and architecture sign-off route for M1 is agreed with the Client, including who approves. | An M1 sign-off checklist with the named Client approver and the date of the review meeting. | P1 |
| Day 30 | Tue 09 Feb 2027 | First SteerCo pack issued showing hours burned against the budget and forecast to the next milestone. | The SteerCo pack with burn against budget hours, top risks and decisions needed, acknowledged by the Client sponsor. | P2 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has repository, environment and Client AWS account access requests raised, and has read the SOW architecture clauses. | A list of access requests with owners and status, and a short note of open architecture questions. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft architecture overview covering frontend, Portal API, PostgreSQL 16, AWS hosting, Okta sign-in and Epic integration. | The draft overview shared with the team, with the first decisions and alternatives recorded. | W13 |
| End of week 2 | Fri 22 Jan 2027 | Architecture pack for M1 reviewed with the Client and code review rules agreed with the team. | The decision log, the code review checklist and the M1 approver's review comments. | P1 |
| Day 30 | Tue 09 Feb 2027 | Code reviews are running on all streams and Build 1 technical decisions are logged. | Reviewed and merged changes from at least backend, frontend and integration, and an updated decision log. | W13 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Access to the Client's AWS account and the code repository is confirmed with the permissions needed to start. | A written list of the access granted, by whom, and a successful sign-in test. | W9 |
| End of week 1 | Fri 15 Jan 2027 | Terraform structure and state approach agreed with the tech lead for staging and production. | A repository with module layout and documented state approach, reviewed by the tech lead. | P1 |
| End of week 2 | Fri 22 Jan 2027 | First CI/CD pipeline builds and tests a placeholder service and deploys to a staging environment. | A pipeline run showing build, test and deploy stages passing, with a rollback step documented. | W9 |
| Day 30 | Tue 09 Feb 2027 | Staging monitoring shows health, errors and latency with a first alert routed to a named responder. | A monitoring view for staging and a test alert received by the responder. | P2 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Local environment runs the Portal API skeleton against PostgreSQL 16. | A health endpoint returns a successful response and setup steps in the README work for a second engineer. | W3 |
| End of week 1 | Fri 29 Jan 2027 | The 61 adjudication codes and their member-friendly messages are listed and a draft data model for the mapping exists. | A code-to-message table covering all 61 codes, reviewed by the tech lead. | W4 |
| End of week 2 | Fri 05 Feb 2027 | Sign-in against the Client's Okta tenant works in a non-production environment with token checks in the API. | A passing test that accepts a valid token and rejects a token with the wrong audience or expired time. | W5 |
| Day 30 | Tue 23 Feb 2027 | First member claims endpoints are merged with tests. | Merged reviewed changes with passing pipeline results and endpoint documentation. | W3 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | React 18 and TypeScript application builds and runs locally from the supplied designs repository. | The application loads in a browser from a clean checkout following the README. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Sign-in shell and claims list screen built against sample data with loading, empty and error states. | A demo of the three states, reviewed by the tech lead. | W1 |
| End of week 2 | Fri 05 Feb 2027 | CMS-1500 data set fields are inventoried and mapped to provider form sections. | A field inventory table agreed with the backend engineer and tech lead. | W2 |
| Day 30 | Tue 23 Feb 2027 | Member claims view and deductible and out-of-pocket progress run in the staging environment and can be used by keyboard alone. | A demo in staging and a keyboard-only walkthrough recorded in the review notes. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Access requests for Epic's FHIR R4 test environment and SMART Backend Services registration are raised with the Client's Epic team. | A request log with the Client contact, the details requested and the status. | W7 |
| End of week 1 | Fri 29 Jan 2027 | Resource mapping sheet for Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit to the portal data model. | A mapping sheet with a source field, target field and handling rule for each, reviewed by the backend engineer. | W7 |
| End of week 2 | Fri 05 Feb 2027 | Token retrieval through SMART Backend Services works against the test environment. | A successful token request log without secrets, and the private key stored outside the code. | W7 |
| Day 30 | Tue 23 Feb 2027 | First resource is fetched with paging and retry behaviour tested. | Automated tests that simulate a failed page and show a complete, duplicate-free result. | P2 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read clause 2.7 and drafted an accessibility test plan outline for the member portal. | A one-page outline listing the standard, tools, screens and the screen readers (NVDA and VoiceOver). | W6 |
| End of week 1 | Fri 29 Jan 2027 | Test setups for NVDA and VoiceOver are ready and have been tried on an early screen. | A setup note and a first test record with tool, steps and what was announced. | W6 |
| End of week 2 | Fri 05 Feb 2027 | Accessibility acceptance criteria are attached to member portal stories. | Stories in the backlog carry criteria agreed with the frontend engineer. | P2 |
| Day 30 | Tue 23 Feb 2027 | First accessibility check of early member portal screens with a defect log. | A defect log with steps, tool, expected and actual result, shared with the frontend engineer. | W6 |

### Security engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read clauses 7.2 and 7.3 and the architecture overview, and has the access needed to review designs. | A list of questions on audit logging and the access granted, shared with the tech lead. | W11 |
| End of week 1 | Fri 29 Jan 2027 | Audit logging requirements specified: entry fields, 6-year retention, export and protection of the log. | A requirements note reviewed by the tech lead and the backend engineer. | W11 |
| End of week 2 | Fri 05 Feb 2027 | Procedure for triaging penetration test findings is written, with severity, owner and verification steps. | A triage procedure showing the rule that all critical and high findings are fixed before M4. | W10 |
| Day 30 | Tue 23 Feb 2027 | Audit event capture for member-record views works in staging. | A test showing an entry for a record view and a failed view, and a sample export. | P2 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Sanitised sample AS/400 fixed-width export files and their layout specification are obtained. | Files and layout document stored in the approved location, with no real client data in the repository. | W8 |
| End of week 1 | Fri 26 Mar 2027 | Record layouts are documented with field positions, lengths, types, encoding and date formats. | A layout document reviewed with the Client data owner and the backend engineer. | W8 |
| End of week 2 | Fri 02 Apr 2027 | A parser reads the sample files and writes rejected records with reasons. | A run report showing rows read, parsed and rejected, with sample rejects explained. | W8 |
| Day 30 | Tue 20 Apr 2027 | A first end-to-end load of the sample data into PostgreSQL 16 with reconciliation. | A reconciliation report comparing counts and key totals between the files and the database. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 7.25 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
