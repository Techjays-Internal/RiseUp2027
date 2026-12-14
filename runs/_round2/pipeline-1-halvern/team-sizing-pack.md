# Team-sizing pack: ClaimsBridge Member & Provider Portal

SOW `sow-halvern-claims` · project start Mon 11 Jan 2027 · generated 2026-12-17 12:35 · model `sonnet`

> **Status: READY FOR REVIEW.** Numbers and dates come from fixed rules in `kit/rules/sizing_rules.json`; the delivery manager approves before anything is shared.

## Summary

- Total effort: **164.5 person-weeks** against the SOW estimate of 147.5 (+11.5%).
- **Budget flag:** Plan is 11.5% over the SOW estimate: trim scope or raise a change request before kickoff.
- Peak: **10.75 FTE** in P3.
- Roles to fill: 9. Not staffed on purpose: 7 items (see below).

## Staffing plan

| Role | Seniority | P1 (1-2) | P2 (3-10) | P3 (11-16) | P4 (17-18) | P5 (19-20) | Person-weeks | Starts | Interview by | Why (SOW clause) |
|---|---|---|---|---|---|---|---|---|---|---|
| Delivery manager | senior | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.1 |
| Tech lead | lead | 1 | 1 | 1 | 1 | 1 | 20 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 4.2 |
| DevOps engineer | mid | 1 | 1 | 1 | · | 1 | 18 | Mon 11 Jan 2027 | Mon 21 Dec 2026 | 6.3 |
| Backend engineer | mid | · | 2.25 | 2 | · | · | 30 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.3, 2.4, 2.5 |
| Frontend engineer | mid | · | 1 | 1 | · | · | 14 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.1, 2.2 |
| Integration engineer | senior | · | 1.75 | 1.5 | · | · | 23 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | A.1, A.3 |
| QA engineer | mid | · | 1.25 | 1.5 | 1 | 0.5 | 22 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 2.7 |
| Security engineer | senior | · | 0.25 | 0.25 | 1 | · | 5.5 | Mon 25 Jan 2027 | Mon 04 Jan 2027 | 7.2, 7.3 |
| Data engineer | senior | · | · | 1.5 | · | 1.5 | 12 | Mon 22 Mar 2027 | Mon 01 Mar 2027 | 6.2 |
| **Team FTE** | | **3** | **9.5** | **10.75** | **4** | **5** | **164.5** | | | |

Phases: P1 Discovery & setup (Mon 11 Jan 2027 to Fri 22 Jan 2027); P2 Build 1 (Mon 25 Jan 2027 to Fri 19 Mar 2027); P3 Build 2 (Mon 22 Mar 2027 to Fri 30 Apr 2027); P4 UAT & hardening (Mon 03 May 2027 to Fri 14 May 2027); P5 Go-live & hypercare (Mon 17 May 2027 to Fri 28 May 2027).

## Not staffed, on purpose

| Item | Would need | Why not | Clause |
|---|---|---|---|
| UI/UX design and design system (supplied by Fernhill Studio) | UX designer | client owned | 2.6 |
| Configuration inside Epic | Integration engineer | client owned | 5.3 |
| Mobile applications (iOS and Android) | Mobile engineer | later phase | 6.4 |
| Machine-learning fraud scoring on provider claims | ML engineer | later phase | 6.5 |
| Execution of the penetration test | Security engineer | third party owned | 7.2 |
| Hosting operations after hypercare | DevOps engineer | third party owned | 6.3 |
| PDF generation for explanation of benefits | Backend engineer | client owned | A.3 |

## Open questions for the client

- **CI/CD service:** Which CI/CD service or tool should be used for the build and release pipelines? The SOW does not name one. (blocks: DevOps engineer)
- **Monitoring tooling:** Which monitoring and alerting tool should be set up and handed over to Tessaro Cloud? The SOW does not name one. (blocks: DevOps engineer)
- **Migration load testing:** Which tools and environment should be used for the two dress rehearsals and the production load of the 22 million row history? The SOW does not name them. (blocks: Data engineer, QA engineer)

## Workstreams found in the SOW

- **W1 Member portal web application** (Frontend engineer, M, P2) · clause 2.1 · stack: React 18 with TypeScript  
  > A responsive web application (React 18, TypeScript) where members sign in, view claims
- **W2 Provider portal (claim submission, attachments, tracking)** (Frontend engineer, M, P3) · clause 2.2 · stack: React 18 with TypeScript, CMS-1500 data set  
  > A responsive web application in the same codebase where providers submit claims
- **W3 Portal API backend service** (Backend engineer, M, P2, P3) · clause 2.3 · stack: Python 3.12 with FastAPI, PostgreSQL 16, AWS (ECS Fargate, RDS, S3, CloudFront)  
  > A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record
- **W4 Claims status rules module and admin screen** (Backend engineer, M, P2, P3) · clause 2.4 · stack: React 18 with TypeScript, Python 3.12 with FastAPI  
  > A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages
- **W5 Okta OIDC sign-in (application side)** (Backend engineer, S, P2) · clause 2.5 · stack: Okta OIDC  
  > Orbitline configures the application side; the Client's identity team configures Okta.
- **W6 Epic FHIR integration layer (read and write-back with retry queue)** (Integration engineer, L, P2, P3) · clause A.1 · stack: FHIR R4 API (Epic), SMART Backend Services authentication  
  > Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry
- **W7 Explanation-of-benefits PDF retrieval via document service** (Integration engineer, S, P2) · clause A.3 · stack: Client document service REST endpoint  
  > Orbitline calls its REST endpoint and does not build PDF generation.
- **W8 Legacy claims history ETL migration** (Data engineer, L, P3, P5) · clause 6.2 · stack: PostgreSQL 16  
  > Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL
- **W9 Infrastructure as code, CI/CD and monitoring** (DevOps engineer, M, P1, P2, P3, P5) · clause 6.3 · stack: AWS (ECS Fargate, RDS, S3, CloudFront), Terraform  
  > Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.
- **W10 WCAG 2.2 AA accessibility testing and fixes** (QA engineer, M, P3, P4) · clause 2.7 · stack: WCAG 2.2 Level AA, NVDA and VoiceOver screen readers  
  > Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT
- **W11 Penetration-test triage and remediation, HIPAA security risk questionnaire** (Security engineer, M, P4) · clause 7.2  
  > Orbitline triages findings and remediates all critical and high findings before M4.
- **W12 Audit logging of member-record views (6-year retention, exportable)** (Security engineer, S, P2, P3) · clause 7.3 · stack: PostgreSQL 16  
  > Audit logs of every member-record view must be retained for 6 years and be exportable
- **W13 Delivery management, status and SteerCo** (Delivery manager, M, P1, P2, P3, P4, P5) · clause 4.1  
  > Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.
- **W14 Technical leadership, architecture and code review** (Tech lead, M, P1, P2, P3, P4, P5) · clause 4.2  
  > Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

## Interview scorecards

Score each competency 1 to 4 against the anchors. Must-haves scored below 3 end the process for this project.

### Delivery manager

**Milestone protection across dependent workstreams** [MUST] · clause 4.1

Question: M3 needs the provider portal feature-complete and the migration dress rehearsal passed, and the data engineer only joins when Build 2 starts. How would you track and protect M3 across the front-end, Epic integration and migration work?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes tracking as status meetings only and names no dependency between the provider portal, the integration layer and the migration. | Names M3 and one dependency, such as the rehearsal needing the target schema, but gives no owner, indicator or escalation point. | States both M3 conditions, maps dependencies between the provider portal, the Epic integration and the ETL work, names an owner and a measurable weekly indicator for each, and gives an escalation trigger. | Does everything in three and also proposes a re-sequencing or fallback option, states its effect on M4, and says how it would be put to the SteerCo. |

**Budget variance and change control** [MUST] · clause 4.1

Question: The staffing plan totals 164.5 person-weeks against a SOW estimate of 147.5, which is 11.5% over. How do you raise this with the Client before kickoff and what options do you bring?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Would absorb the overrun silently or does not say who it is raised with. | Says the variance must be raised but offers no options, or offers only 'ask for more budget'. | Quotes the variance, brings at least two options (trim scope, or a change request), says what each does to the milestones, and names the Client decision-maker and the forum for the decision. | Does everything in three and also ties each option to specific workstreams and phases, and states what would be agreed in writing before work continues. |

**Weekly status and SteerCo reporting** [MUST] · clause 4.1

Question: Describe the weekly status report and SteerCo pack you would issue for ClaimsBridge. What goes in them, and what would make you report a milestone as at risk?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a list of tasks completed with no link to milestones M1 to M5. | Reports progress against milestones but gives no at-risk criteria or owners for actions. | Reports progress against the next milestone, burn against plan, top risks with owners, decisions needed from the Client and the open questions, and defines at-risk as a stated measurable condition. | Does everything in three and also shows trend over several weeks, separates Client-side dependencies from team-side ones, and states what the SteerCo is asked to decide. |

**Go-live and hypercare readiness** [nice] · clause 4.1

Question: M5 covers go-live and then hypercare exit. What do you need agreed before go-live, and how is hypercare exit decided?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes go-live as a deployment event and gives no hypercare exit condition. | Lists a go-live checklist but no hypercare exit criteria or named approvers. | Lists go-live entry conditions (UAT exit and security sign-off at M4, migration load verified), defines hypercare exit criteria such as open defect thresholds, and names who approves. | Does everything in three and also plans daily hypercare triage, a handover checklist and a rollback decision point agreed with the Client beforehand. |

Red flags: Treats the 11.5% plan variance as something to hide or to resolve by asking the team to work longer.; Reports only activity completed and never ties status to milestones M1 to M5.; Cannot say which Client decisions are outstanding and who owns them.; Gives no escalation route when a Client dependency slips.

### Tech lead

**Architecture decisions for the shared portal** [MUST] · clause 4.2

Question: The member and provider portals share one codebase, the API is FastAPI on PostgreSQL 16, and everything is deployed in the Client's AWS account. Which architecture decisions would you want signed off at M1, and how do you record them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names technologies from the SOW but no decisions, or says the architecture will emerge during the build. | Lists some decisions such as module layout and the database, but records no rationale and names no sign-off owner. | Names concrete decisions (separation of member and provider access in the shared codebase, API boundaries, where Epic integration sits, how audit logging and the 61-code status rules fit), records each with rationale and alternatives, and says who signs off. | Does everything in three and also states the consequences of each decision for the M2 and M3 scope and how decisions would be revisited if a constraint changes. |

**Code review standard** [MUST] · clause 4.2

Question: A pull request changes how the 61 internal adjudication codes map to member-facing status messages. What do you check before approving it, and what blocks the merge?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Comments on style only, or approves if the code runs. | Checks correctness of the change but not tests for all codes, the handling of unmapped codes, or who can change the mapping. | Checks tests that cover every code, a defined fallback for an unmapped code, permissions on the admin screen, no sensitive data in logs, and states the conditions that block a merge. | Does everything in three and also sets a review turnaround expectation, says who reviews which areas, and explains how review avoids becoming a bottleneck for the team. |

**Technical risk on integration and migration** [MUST] · clause 4.2

Question: Pick the two largest technical risks in the Epic FHIR integration and the 22 million row history migration, and say how you would reduce each before M3.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names generic risks such as 'delays' or 'bugs' with no link to this SOW. | Names a specific risk such as Epic availability or load volume but has no plan to reduce it or no evidence that would show it is reduced. | Names two specific risks, gives an early spike or rehearsal for each, states the evidence that retires the risk, and says who owns it. | Does everything in three and also sequences the spikes within Build 1, states what would be cut or moved if a spike fails, and says how the Client is informed. |

**Delegation and mentoring across mixed seniority** [nice] · clause 4.2

Question: The team has mid-level frontend, backend, QA and DevOps engineers and senior integration, data and security engineers. What do you review closely and what do you delegate?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the team will manage itself or reviews everything the same way. | Reviews juniors more closely but names no areas or criteria. | Names areas for close review (authentication, audit logging, Epic write-back) and areas to delegate, and says how feedback is given. | Does everything in three and also plans pairing or design sessions for mid-level engineers and says how decisions made by seniors are still checked. |

Red flags: Proposes decisions without recording them or naming who signs them off.; Wants to approve every change personally rather than set a review standard.; Dismisses the integration layer or migration as routine and names no early risk reduction.; Cannot say what the architecture must provide for M1 sign-off.

### DevOps engineer

**Terraform for the AWS footprint** [MUST] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront), Terraform

Question: Describe how you would define the portal's AWS footprint (ECS Fargate, RDS, S3, CloudFront) in Terraform in the Client's AWS account, including state, environments and how changes are reviewed, so that it can be handed over at M5.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes creating resources by hand or in the console, or does not mention state. | Describes Terraform modules but has no remote state, no separation between staging and production, or no review of plans. | Maps each of ECS Fargate, RDS, S3 and CloudFront to Terraform resources or modules, uses remote state with locking, separates staging and production, reviews the plan before apply, and says what access the Client's account must grant. | Does everything in three and also protects RDS and S3 data from accidental destroy, covers drift detection, and includes a handover walkthrough and runbook. |

**CI/CD pipeline design when the tool is not yet chosen** [MUST] · clause 6.3

Question: The SOW requires CI/CD pipelines but does not name a tool. What would you ask the Client before choosing, and what must the pipelines do for a React front end and a FastAPI backend?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names a favourite tool without asking about constraints. | Lists build, test and deploy stages but asks nothing about the Client's constraints. | Asks which service the Client already has, who runs it after M5 and what access the AWS account allows, and describes build, test, deploy to staging, an approval gate before production and a rollback path. | Does everything in three and also covers secrets handling, applying Terraform changes through the pipeline, and producing evidence for the M4 security sign-off. |

**Monitoring and alerting built for handover** [MUST] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: Monitoring must be set up and handed over at M5, and the tool is not yet named. Which signals would you monitor for the portal on ECS Fargate and RDS, and what makes an alert usable by the team that takes over?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Names only CPU and memory, or names a tool and no signals. | Lists service and infrastructure metrics but gives no thresholds, owners or response steps. | Names signals per component (API availability, error rate and latency, RDS storage and connections, the Epic write-back retry backlog), gives thresholds, an owner and a runbook entry per alert, and treats the tool choice as an open decision. | Does everything in three and also proves alerts fire before handover and ties hypercare exit criteria to the monitored signals. |

**Environment readiness for Build 1** [nice] · clause 6.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: M2 requires the member portal feature-complete in staging. Which environments and platform pieces must exist before Build 1 starts, and how do you provision them?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a staging environment will be created when needed. | Names staging but not what must be in it or how it is created. | Lists what staging must contain (ECS service, RDS database, storage and CDN, Okta application settings, secrets), provisions it through Terraform, and states how developers deploy to it. | Does everything in three and also covers data seeding, cost controls and how production is kept consistent with staging. |

Red flags: States a specific CI/CD or monitoring product as settled before the Client has answered the open questions.; Makes changes in the Client's AWS account by hand rather than through Terraform.; Treats handover at M5 as a document sent at the end rather than something built and walked through during the project.; Cannot explain how a Terraform change is reviewed before it is applied.

### Backend engineer

**FastAPI service for member claims** [MUST] · clause 2.3 · tests Python 3.12 with FastAPI

Question: Design the FastAPI endpoints a signed-in member uses to list their claims and open one claim's status. How do you handle authorization, pagination, validation and errors?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists endpoints with no validation, no pagination and no check that the claim belongs to the caller. | Defines validated endpoints but does not restrict results to the signed-in member or define pagination. | Restricts every query to the member identified by the token, paginates lists, uses typed request and response models, and defines a consistent error format. | Does everything in three and also separates member and provider authorization, makes claim submission safe to retry, and explains how the API contract is shared with the frontend. |

**PostgreSQL 16 as system of record** [MUST] · clause 2.3 · tests PostgreSQL 16

Question: PostgreSQL 16 is the system of record and the 22 million row legacy history will also land in it. What schema and index decisions do you make for claims, attachments and status history, and how do you ship schema changes safely?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes tables with no keys or indexes, or says the schema will change as needed. | Defines tables and keys but does not consider query patterns, volume or how changes are applied. | Defines keys and indexes for the member claim list and status lookups, accounts for the migrated volume, and uses versioned schema changes that are applied by the pipeline and can be rolled back. | Does everything in three and also covers changes without downtime, tests with realistic volume, and agrees schema changes with the data engineer. |

**Configurable claims status rules** [MUST] · clause 2.4 · tests Python 3.12 with FastAPI

Question: The rules module maps 61 internal adjudication codes to member-friendly messages and has an admin screen. How do you design it so a business user can change a mapping safely, and what happens for a code with no mapping?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hard-codes the mapping in the source or does not say how changes are made. | Stores the mapping as data but has no behaviour for unmapped codes and no change record. | Stores mappings as validated configuration, defines a fallback message for unmapped codes, has tests that cover all 61 codes, keeps a change history and restricts the admin screen by permission. | Does everything in three and also adds preview or versioning before publish and reports unmapped codes seen in production. |

**Application side of Okta OIDC sign-in** [MUST] · clause 2.5 · tests Okta OIDC

Question: The Client's identity team configures Okta and you configure the application side. What do you validate on every token, and what do you need from the identity team before you can start?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says Okta handles security or accepts any token that is present. | Validates the token signature only and does not list what is needed from the identity team. | Validates signature, issuer, audience and expiry, checks state and nonce on login, lists the settings needed from the identity team (client details, redirect addresses, issuer), and distinguishes member from provider users. | Does everything in three and also maps Okta claims or groups to member and provider roles, covers logout and session expiry, and defines behaviour when Okta is unavailable. |

**Running the API on ECS Fargate against RDS** [nice] · clause 2.3 · tests AWS (ECS Fargate, RDS, S3, CloudFront)

Question: How does the FastAPI container get its database credentials and Okta settings when it runs on ECS Fargate against RDS in the Client's AWS account, and how do developers run the same service locally?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Puts credentials in the source code or in a committed file. | Uses environment variables for settings but does not say where secrets are stored or how local differs from deployed. | Keeps secrets in a managed store injected at deploy time, keeps configuration separate from code, runs locally with the same configuration names, and exposes a health check for the service. | Does everything in three and also covers least-privilege database access, secret rotation, and failing fast at startup when configuration is missing. |

Red flags: Builds or plans to build PDF generation for explanation of benefits instead of calling the Client's document service.; Returns claims without checking that they belong to the signed-in member.; Trusts a token without validating issuer, audience and expiry.; Plans to hard-code the 61 status mappings in source.

### Frontend engineer

**Member portal in React 18 and TypeScript** [MUST] · clause 2.1 · tests React 18 with TypeScript

Question: Members sign in and view their claims. How do you structure React 18 components and TypeScript types for the claim list and claim detail, including loading, empty and error states?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes one large component with untyped data and no handling of loading or errors. | Splits into components and types the data, but handles only the successful response. | Separates list and detail components, types the API responses, and shows distinct loading, empty and error states, including a session-expired state after sign-in. | Does everything in three and also makes the screens keyboard operable with visible focus, and keeps types in step with the API contract. |

**Provider claim submission with the CMS-1500 data set** [MUST] · clause 2.2 · tests React 18 with TypeScript, CMS-1500 data set

Question: Providers submit claims using the CMS-1500 data set, attach documents and track adjudication status. How do you design the submission form, validation and attachment upload so a provider can recover from an error without losing what they entered?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Uses one long form with errors shown only after the server rejects it. | Validates required fields on the client but loses entered data on a failed submit or upload. | Groups CMS-1500 fields into sections, validates required fields and formats on the client, shows server errors against the field, keeps entered data on failure, and gives a clear message when an attachment fails on size or type. | Does everything in three and also supports saving a draft, announces field errors to assistive technology, and shows adjudication status after submission. |

**Shared codebase for member and provider portals** [MUST] · clause 2.2 · tests React 18 with TypeScript

Question: Both portals live in one codebase. How do you organise routes, shared components and role-based access so provider-only screens never appear for members?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Hides provider screens by not linking to them, with no check of the user's role. | Uses role checks on some routes but duplicates components between the two portals. | Organises shared components separately from member and provider features, protects routes by role from the sign-in identity, and tests that a member cannot reach provider routes. | Does everything in three and also splits the bundles so members do not download provider code, and agrees the role source with the backend engineer. |

**Responsive implementation from supplied designs** [nice] · clause 2.1 · tests React 18 with TypeScript

Question: You receive designs for the claim detail screen at three viewport sizes, and one state, such as an unmapped status, is not shown. What do you do and how do you check responsiveness?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Invents the missing state without asking, or checks only at one screen size. | Asks about the missing state but checks responsiveness only at the sizes drawn in the designs. | Raises the missing state with the design owner and records the answer, builds with flexible layout, and checks widths between and beyond the supplied sizes. | Does everything in three and also adds visual checks for the responsive layouts and tests text resizing and zoom. |

Red flags: Treats accessibility as a QA-only concern and ignores keyboard use.; Loses provider-entered claim data on any error.; Decides design changes without consulting the supplied designs.; Relies on hiding links to enforce provider-only access.

### Integration engineer

**Mapping Epic FHIR R4 resources to the portal data model** [MUST] · clause A.1 · tests FHIR R4 API (Epic)

Question: Epic exposes Patient, Coverage, Claim, ClaimResponse and ExplanationOfBenefit through its FHIR R4 API. How do you map them to the portal data model, and what do you do when a resource lacks a field the portal needs?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Lists the resource names but not how they relate or what portal data they feed. | Maps some resources to portal entities but has no rule for missing or unexpected fields. | Maps each of the five resources to a portal entity, says which flows are read and which are write-back, applies explicit rules for missing fields, and logs unmappable records for review. | Does everything in three and also versions the mapping, tests with recorded sample payloads, and raises field gaps with the Client's Epic team as requests. |

**SMART Backend Services authentication** [MUST] · clause A.1 · tests SMART Backend Services authentication

Question: Explain what the service does to authenticate to Epic with SMART Backend Services: what it holds, what it sends to get an access token, and how it handles expiry.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Describes a user login flow or a static API key. | Says a signed request gets a token but cannot explain key handling or expiry. | Describes a registered client with a public key, a signed client assertion sent to the token endpoint with requested scopes, caching the token until it expires, refreshing it, and keeping the private key as a managed secret outside the code. | Does everything in three and also plans key rotation, handles a rejected token during paging, and covers clock differences. |

**Paging and resilient reads** [MUST] · clause A.1 · tests FHIR R4 API (Epic)

Question: A member has a large number of claims and Epic returns results in pages, with occasional rate limiting and server errors. How does the integration layer read the data?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Reads only the first page, or retries in a tight loop on error. | Follows all pages but retries without backoff or a limit. | Follows page links until complete, retries with backoff and a limit on rate limiting and server errors, resumes without duplicating records, and reports a clear error to the portal on final failure. | Does everything in three and also bounds the load placed on Epic, measures read latency, and has tests that simulate failure midway through paging. |

**Write-back retry queue** [MUST] · clause A.1 · tests FHIR R4 API (Epic), SMART Backend Services authentication

Question: A write-back to Epic times out after the portal has already told the provider the claim was submitted. Describe the retry queue behaviour, how you avoid duplicates, and what the provider sees.

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Retries immediately in a loop or drops the failed write. | Retries with backoff but has no protection against duplicates and shows the provider nothing. | Uses a durable queue with backoff and a retry limit, checks or uses an idempotency key before resubmitting, moves exhausted items to a failed state with an alert, and shows the provider a pending status. | Does everything in three and also reconciles against Epic, preserves order per claim, and exposes queue backlog as a monitored signal. |

**Explanation-of-benefits retrieval from the document service** [nice] · clause A.3 · tests Client document service REST endpoint

Question: The Client's document service creates explanation-of-benefits PDFs and you call its REST endpoint. If it errors or times out when a member opens an explanation, what does your integration do, and what do you agree with the document service owner first?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to generate the PDF in the portal or does not handle failure. | Shows a generic error on failure but sets no timeout or retry and agrees no contract. | Agrees the request key, response format, authentication, error codes and timeout in advance, applies a timeout and limited retry, and shows the member a clear retry message without storing document content in logs. | Does everything in three and also avoids keeping member documents longer than needed and tests against a stub of the endpoint. |

Red flags: Plans to configure anything inside Epic rather than request it from the Client's Epic team.; Stores the private signing key in source control.; Retries failed write-backs with no limit or no duplicate protection.; Offers to build PDF generation instead of calling the document service.

### QA engineer

**WCAG 2.2 Level AA test plan** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: The member portal must conform to WCAG 2.2 Level AA. Build a test plan for the claim list and claim detail screens: what is tested automatically, what manually, and what is the pass criterion?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs one automated scan and calls the screens conformant. | Lists automated and manual checks but does not link them to WCAG success criteria. | States that automated tools find only part of the issues, lists manual checks (keyboard operation, focus order, contrast, labels, error identification, zoom and reflow), maps findings to WCAG 2.2 AA criteria, and sets zero open AA failures as the entry condition for UAT. | Does everything in three and also covers the criteria new in WCAG 2.2, such as focus not obscured, target size and accessible authentication, and tracks defects to closure by severity. |

**Manual screen-reader passes with NVDA and VoiceOver** [MUST] · clause 2.7 · tests NVDA and VoiceOver screen readers

Question: How do you run the manual passes with NVDA and VoiceOver before UAT: which journeys, what you record, and why both screen readers?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says a screen reader will be switched on and used for a quick check. | Names journeys but has no script and records only pass or fail. | Scripts the journeys (sign-in, claim list, claim detail), records what each screen reader announces against what is expected, and logs defects with reproduction steps and the WCAG criterion. | Does everything in three and also explains how the two screen readers differ in what they reveal, retests fixes, and keeps evidence for UAT exit. |

**Triage and verification of accessibility fixes** [MUST] · clause 2.7 · tests WCAG 2.2 Level AA

Question: Accessibility fixes arrive under time pressure before M4. How do you decide what must be fixed before UAT exit, and how do you confirm a fix has not caused a regression?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Treats every defect as equal or leaves the order to the developers. | Ranks defects by severity but has no rule for what blocks UAT exit and does not retest. | Defines which AA failures block UAT exit, agrees the order with the tech lead, retests each fix with the original steps, and reruns checks on related screens. | Does everything in three and also adds a regression check for fixed issues and reports remaining risk to the delivery manager with a recommendation. |

**Automated accessibility checks in the build** [nice] · clause 2.7 · tests WCAG 2.2 Level AA

Question: How would you get automated accessibility checks to run on every build so regressions are found before the manual passes?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to run automated checks once before UAT. | Runs automated checks regularly but does not link them to the build or act on results. | Runs checks on each build for key screens, fails the build on defined violations, and reports results by WCAG criterion to the team. | Does everything in three and also keeps a baseline of known issues so new failures stand out and coordinates tool choice with the DevOps engineer. |

Red flags: Treats a clean automated scan as proof of WCAG 2.2 AA conformance.; Tests with only one screen reader.; Names a migration load-testing tool or environment as decided when the SOW does not name one.; Logs accessibility defects without the success criterion or reproduction steps.

### Security engineer

**Audit logging of member-record views** [MUST] · clause 7.3 · tests PostgreSQL 16

Question: Every member-record view must be logged, kept for 6 years and be exportable. How do you design this in PostgreSQL 16: what you record, how you protect it, how you export it and how you control its growth?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Relies on general application logs or records only logins. | Records who and when but not which record, or has no retention or export plan. | Records user identity, the member record viewed, time, source and action, restricts change to the entries, keeps them for 6 years with a defined archival or partitioning approach, defines the export format and filters, and keeps record contents out of the log. | Does everything in three and also tests that every view path in the member and provider portals writes an entry, adds tamper evidence, and measures the performance cost. |

**Penetration-test triage and remediation** [MUST] · clause 7.2

Question: The independent firm's report arrives with critical, high and lower findings, and all critical and high must be remediated before M4. How do you triage, assign, verify fixes, and handle a high finding you believe is a false positive or cannot fix in time?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Plans to fix findings in the order they appear or to argue with the report. | Ranks by severity but has no owner, verification step or route for a disputed finding. | Ranks by severity, assigns each critical and high finding an owner and a fix target ahead of M4, verifies each fix by retest, and takes any disputed or unfixable finding to the tech lead and the Client with evidence. | Does everything in three and also groups findings by root cause, tracks status in the status report, and states what residual-risk wording goes into the sign-off. |

**HIPAA security risk questionnaire evidence** [MUST] · clause 7.2

Question: You complete the HIPAA security risk questionnaire for this system. How do you gather evidence for access control, audit logging and encryption across the portal, the database and AWS?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Answers from memory without evidence. | Collects some evidence but does not link answers to the actual design or the people who own each area. | Maps each questionnaire area to a part of the system, collects evidence such as sign-in settings, audit log design and encryption configuration, names the owner for each answer, and flags gaps. | Does everything in three and also begins collecting during the build and keeps a reusable evidence list for the sign-off. |

**Evidence for security sign-off at M4** [nice] · clause 7.2

Question: What evidence would you assemble to support security sign-off at M4, and who needs to see it?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Says the pen test report is enough. | Lists the report and the fixes but not the questionnaire or who approves. | Assembles the findings log with status, retest results, the completed questionnaire and the audit logging confirmation, and names the approvers on both sides. | Does everything in three and also states residual risks with owners and agrees the evidence format with the Client in advance. |

Red flags: Proposes to run or re-run the penetration test rather than triage the independent firm's findings.; Logs member record contents in the audit log.; Proposes no owner or deadline for critical or high findings.; Leaves the audit retention and export requirement unmet for any access path.

### Data engineer

**Mapping, cleansing and loading legacy claims history** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: You must map, cleanse and load a 22 million row legacy claims history into PostgreSQL 16. How do you profile the data, define cleansing rules and decide which records are fixed and which are rejected?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Starts writing load jobs with no profiling and no rule for bad records. | Profiles the data but has no agreed cleansing rules or reject handling. | Profiles volumes, nulls and invalid values, writes a mapping and cleansing specification agreed with the Client's data owner, distinguishes fix from reject, and produces a reject report for review. | Does everything in three and also versions the specification, traces each target field to its source, and measures data quality before and after cleansing. |

**Dress rehearsal pass criteria and reconciliation** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: M3 requires a passed migration dress rehearsal, and a second rehearsal and the production load follow. What does 'passed' mean, how do you reconcile source against target, and what do you do if the counts differ?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Compares total row counts only. | Compares counts and spot-checks a few records but sets no pass criteria in advance. | Agrees pass criteria with the Client beforehand, reconciles counts per table, totals on amounts and sample record comparisons, reviews rejects, repeats the run from a clean state, and investigates every difference before sign-off. | Does everything in three and also reconciles by claim status, automates the report for Client sign-off, and uses rehearsal timings to forecast the production window. |

**Restartable production load** [MUST] · clause 6.2 · tests PostgreSQL 16

Question: The production load happens around go-live. How do you load 22 million rows into PostgreSQL so the job can restart after a failure without duplicates, and what is your rollback plan?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Runs one load job and restarts from the beginning on failure. | Loads in batches but has no checkpoint and no duplicate protection. | Loads in batches with checkpoints, makes reruns safe against duplicates, plans index and constraint handling, uses throughput measured in rehearsal, and states a rollback or restore step. | Does everything in three and also plans for changes made after the extract, rehearses the rollback, and agrees a go or no-go checkpoint with the delivery manager. |

**Protecting member data in non-production** [nice] · clause 6.2 · tests PostgreSQL 16

Question: The rehearsals need realistic data but the history contains member claims. How do you protect that data outside production?

| 1 does not meet | 2 partly | 3 meets | 4 exceeds |
|---|---|---|---|
| Copies production-like data to any environment that is convenient. | Limits access informally but has no rule on what data may be used. | Agrees with the Client what data may be used in rehearsals, restricts access to named people, masks fields where the rehearsal allows it, and removes the data when it is no longer needed. | Does everything in three and also records access, proves the removal, and checks that logs and reject reports do not contain member details. |

Red flags: Names a specific migration tool or rehearsal environment as settled before the Client has answered the open question.; Defines 'passed' only as 'the job finished'.; Cannot say how a failed production load is restarted or reversed.; Moves member data into non-production without agreement or access limits.

## Onboarding milestones

### Delivery manager (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the SOW and staffing plan and prepared a note on the plan being 11.5% over the SOW estimate, with options and the three open questions (CI/CD service, monitoring tool, migration test tooling) assigned to owners. | Variance note and open-question list with owners shared with the tech lead and the Client sponsor. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Kickoff held, and the weekly status format and SteerCo pack format agreed with the Client. | Kickoff notes circulated and the status template approved by the Client sponsor. | W13 |
| End of week 2 | Fri 22 Jan 2027 | The M1 sign-off pack for backlog and architecture is ready and taken to the Client for approval, and the decision on the plan variance is recorded. | Recorded Client approval of M1 and a written decision on the variance options. | P1 |
| Day 30 | Tue 09 Feb 2027 | Reporting rhythm is running: status issued every week and the first SteerCo pack delivered, with burn against plan. | Weekly status reports on file for each week since start and the first SteerCo pack presented. | W13 |

### Tech lead (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the technical sections of the SOW and listed architecture questions and assumptions. | Question and assumption list shared with the delivery manager and the Client's technical contact. | P1 |
| End of week 1 | Fri 15 Jan 2027 | Draft architecture covers the portals, API, PostgreSQL database, Epic integration layer, document service call, Okta sign-in, audit logging and migration. | Architecture draft circulated to the team with decisions logged and rationale stated. | W14 |
| End of week 2 | Fri 22 Jan 2027 | Architecture and backlog accepted for M1, and a code review checklist and merge rules agreed with the team. | Recorded M1 sign-off and the review checklist committed in the repository. | P1 |
| Day 30 | Tue 09 Feb 2027 | Build 1 is running under the review rules, with the application skeleton deployed to staging. | Review records show every merged change was reviewed against the checklist, and staging serves the skeleton. | W14 |

### DevOps engineer (starts Mon 11 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 11 Jan 2027 | Has read the infrastructure clauses and has access to the Client's AWS account. | Confirmed login to the AWS account and a written list of the resources to be created. | W9 |
| End of week 1 | Fri 15 Jan 2027 | Terraform repository with remote state is in place for the environments. | A plan runs cleanly against an empty environment and has been reviewed by the tech lead. | W9 |
| End of week 2 | Fri 22 Jan 2027 | Staging baseline is provisioned through Terraform, and the CI/CD service and monitoring tool questions are put to the Client with options. | Staging resources created from code, and the written decision requests sent with named owners. | P1 |
| Day 30 | Tue 09 Feb 2027 | A merged change builds, tests and deploys the API and front end to staging automatically, using the service the Client confirmed. | Pipeline run log showing a merge deployed to staging, and a rollback rehearsed once. | W9 |

### Backend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Local development environment runs the API against a local PostgreSQL 16 database, and the relevant SOW clauses on the API, status rules and sign-in have been read. | Health check responds locally and the engineer can state the three workstream scopes. | W3 |
| End of week 1 | Fri 29 Jan 2027 | First member endpoint for the claim list is merged, restricted to the signed-in member and covered by tests. | Merged pull request reviewed by the tech lead with passing tests. | W3 |
| End of week 2 | Fri 05 Feb 2027 | Okta sign-in on the application side works in staging using the settings supplied by the Client's identity team. | A test user signs in on staging, and the API rejects a token with a wrong audience or expired time. | W5 |
| Day 30 | Tue 23 Feb 2027 | First version of the status rules module loads the mapping configuration and handles unmapped codes. | Test report showing each of the 61 codes has a mapping or the defined fallback. | W4 |

### Frontend engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | The React 18 and TypeScript app builds locally and the supplied designs are accessible to the engineer. | Local build succeeds and the design links are noted in the repository readme. | W1 |
| End of week 1 | Fri 29 Jan 2027 | Sign-in landing and claim list shell are built and responsive at the agreed screen widths. | Merged pull request with screenshots at each width, reviewed by the tech lead. | W1 |
| End of week 2 | Fri 05 Feb 2027 | Claim list and detail use the staging API with loading, empty and error states. | Demo to the tech lead and QA engineer, with the error states shown. | W1 |
| Day 30 | Tue 23 Feb 2027 | Member portal journeys are demonstrable in staging and have had a first keyboard-only check with the QA engineer. | Recorded demo and the QA defect list from the keyboard check. | P2 |

### Integration engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the integration appendices and listed the Epic and document service access needed, with the five FHIR resources and fields the portal requires. | Access requests sent to the Client's teams and the resource and field list shared with the tech lead. | W6 |
| End of week 1 | Fri 29 Jan 2027 | Service obtains an access token from Epic's non-production endpoint using SMART Backend Services, with the signing key held as a secret. | Token request log showing success and refresh before expiry, and no key in the repository. | W6 |
| End of week 2 | Fri 05 Feb 2027 | First read flow with paging and mapping to the portal data model works for Patient and Coverage. | Automated test using recorded sample responses, reviewed by the tech lead. | W6 |
| Day 30 | Tue 23 Feb 2027 | Claims read path works end to end in staging, explanation-of-benefits retrieval calls the document service endpoint, and the write-back retry queue design has been reviewed. | Staging demo showing a claim list and an explanation opened through the document service, plus the signed-off queue design. | W7 |

### QA engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has staging access and a first WCAG 2.2 AA checklist drafted from the SOW's accessibility clause. | Confirmed access and the checklist saved in the project space. | W10 |
| End of week 1 | Fri 29 Jan 2027 | Accessibility acceptance criteria are attached to the member portal backlog items, and the open question on migration test tooling is noted as a dependency. | Criteria visible on the backlog items and agreed by the tech lead. | W10 |
| End of week 2 | Fri 05 Feb 2027 | Automated accessibility checks run on the first completed screens. | Baseline report listing findings by WCAG success criterion. | W10 |
| Day 30 | Tue 23 Feb 2027 | First scripted manual pass with NVDA and VoiceOver completed on one finished journey. | Recorded results per screen reader and defects logged with steps and criterion. | W10 |

### Security engineer (starts Mon 25 Jan 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 25 Jan 2027 | Has read the security clauses and traced each requirement to a workstream. | Requirement list covering audit logging, penetration-test remediation and the HIPAA questionnaire shared with the tech lead. | W12 |
| End of week 1 | Fri 29 Jan 2027 | Audit log design for member-record views is agreed, including fields, retention for 6 years and export. | Design note approved by the tech lead. | W12 |
| End of week 2 | Fri 05 Feb 2027 | A member-record view creates an audit entry end to end in staging, and export is demonstrated. | Test showing a log entry for a view and an exported file containing it. | W12 |
| Day 30 | Tue 23 Feb 2027 | Findings triage process and the HIPAA questionnaire evidence list are drafted. | Process document and evidence tracker shared with the delivery manager. | W11 |

### Data engineer (starts Mon 22 Mar 2027)

| When | Date | Outcome | Evidence it is done | Serves |
|---|---|---|---|---|
| Day 1 | Mon 22 Mar 2027 | Has access to the legacy data description and the target PostgreSQL schema, and has read the migration clause. | Data dictionary and schema received, and access confirmed by the Client's data owner. | W8 |
| End of week 1 | Fri 26 Mar 2027 | Legacy data is profiled for volume, nulls and invalid values. | Profiling report reviewed with the Client's data owner. | W8 |
| End of week 2 | Fri 02 Apr 2027 | Mapping and cleansing specification is drafted, a sample load runs in non-production, and the open question on rehearsal tools and environment is raised with the Client. | Mapping specification circulated for sign-off, and a sample load reconciled against source. | W8 |
| Day 30 | Tue 20 Apr 2027 | Dress rehearsal is run against agreed pass criteria in the environment the Client confirmed. | Rehearsal report with reconciliation results, reject report and run timings. | P3 |

## Rules applied

- FTE per workstream by complexity {'S': 0.25, 'M': 1.0, 'L': 1.5}, summed per phase, rounded up to 0.25
- QA floor: 1 QA per 4 developer FTE in every phase with developers
- Tech lead 1.0 FTE in every phase; delivery manager 1.0 FTE (delivery team peak 8.75 FTE)
- Seniority: lead for tech lead; senior for delivery manager, ['integration_engineer', 'security_engineer', 'data_engineer'] and any role with an L workstream; else mid
- Interview-by date = role start minus 3 weeks
- Budget check: flag above +10% or below -15%

## Approval

Checked against the SOW and approved for hiring by: ____________________ (delivery manager) · date: __________
