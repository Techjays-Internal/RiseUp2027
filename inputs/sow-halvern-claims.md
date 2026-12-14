# Statement of Work No. 3: ClaimsBridge Member & Provider Portal

**Between:** Halvern Health Partners ("Client") and Orbitline Software Pvt Ltd ("Orbitline")
**Under:** Master Services Agreement dated 2 March 2026
**SOW effective date:** 4 January 2027
**Project start:** Monday 11 January 2027
**Target go-live:** Friday 21 May 2027

> Synthetic document written for the Rise Up 2027 bootcamp. Halvern Health Partners, Orbitline and ClaimsBridge are invented. No real client data.

## 1. Background

1.1 Halvern Health Partners administers health plans for 410,000 members across three US states. Members and providers check claim status today by phone; the call centre handles about 38,000 claim-status calls a month.

1.2 The Client wants a self-service web portal where members see their claims and explanation of benefits, and providers submit and track claims.

## 2. Scope of services

2.1 **Member portal.** A responsive web application (React 18, TypeScript) where members sign in, view claims, download explanation-of-benefits PDFs, and see deductible and out-of-pocket progress.

2.2 **Provider portal.** A responsive web application in the same codebase where providers submit claims (CMS-1500 data set), attach documents, and track adjudication status.

2.3 **Portal API.** A backend service in Python 3.12 using FastAPI, with PostgreSQL 16 as the system of record, deployed on AWS (ECS Fargate, RDS, S3, CloudFront) in the Client's AWS account.

2.4 **Claims status rules.** A configurable rules module that maps the Client's 61 internal adjudication codes to member-friendly status messages and next steps. Business users maintain the mapping through an admin screen.

2.5 **Identity.** Member and provider sign-in through the Client's existing Okta tenant using OIDC. Orbitline configures the application side; the Client's identity team configures Okta.

2.6 **Design.** The Client's brand agency, Fernhill Studio, supplies the design system and final screen designs for both portals by the end of Week 2. Orbitline implements the supplied designs and does not provide UI/UX design services under this SOW.

2.7 **Accessibility.** The member portal must conform to WCAG 2.2 Level AA. Orbitline tests conformance with automated tools and manual screen-reader passes (NVDA and VoiceOver) before UAT, and fixes failures.

## 3. Phases and milestones

| Phase | Weeks | Dates | Milestone (Client acceptance) |
|---|---|---|---|
| P1 Discovery & setup | 1–2 | 11 Jan – 22 Jan 2027 | M1: Backlog and architecture signed off, 22 Jan |
| P2 Build 1 | 3–10 | 25 Jan – 19 Mar 2027 | M2: Member portal feature-complete in staging, 19 Mar |
| P3 Build 2 | 11–16 | 22 Mar – 30 Apr 2027 | M3: Provider portal feature-complete, migration dress rehearsal passed, 30 Apr |
| P4 UAT & hardening | 17–18 | 3 May – 14 May 2027 | M4: UAT exit and security sign-off, 14 May |
| P5 Go-live & hypercare | 19–20 | 17 May – 28 May 2027 | M5: Go-live 21 May; hypercare exit 28 May |

## 4. Team and governance

4.1 Orbitline provides a delivery manager accountable for the plan, weekly status and the SteerCo pack.

4.2 Orbitline provides a technical lead for the full engagement who owns architecture decisions and code review.

4.3 Weekly status call; fortnightly SteerCo with the Client's VP of Member Experience.

4.4 Estimated effort for this SOW is **5,900 person-hours** across all Orbitline roles, at 40 hours per person-week. Orbitline will raise a change request before exceeding this estimate by more than 10 percent.

## 5. Client responsibilities

5.1 Provide a named product owner available at least 50 percent of the time.

5.2 Provide FHIR API credentials and a non-production Epic environment by the end of Week 2.

5.3 The Client's Epic team owns all configuration inside Epic. Orbitline does not configure Epic.

5.4 Provide UAT testers (minimum 6) for Weeks 17–18.

## 6. Assumptions

6.1 Designs from Fernhill Studio arrive on time; a delay moves M2 day for day.

6.2 Legacy claims history (7 years, about 22 million rows) is supplied as fixed-width export files from the Client's AS/400 claims system. Orbitline builds the extract-transform-load jobs that map, cleanse and load this history into PostgreSQL, and runs two dress rehearsals in Build 2 before the production load in Week 19.

6.3 The Client's managed service provider, Tessaro Cloud, takes over hosting operations after hypercare. Orbitline sets up infrastructure as code (Terraform), CI/CD pipelines and monitoring, and hands them over at M5.

6.4 Mobile applications (iOS and Android) are planned for a Phase 2 engagement and are not part of this SOW.

6.5 Machine-learning fraud scoring on provider claims was discussed during pre-sales and will be explored in a separate future engagement; it is out of scope here.

## 7. Compliance

7.1 The portals process protected health information. Orbitline works under the Business Associate Agreement signed with the MSA.

7.2 Before go-live, an independent firm engaged by the Client runs a penetration test in Week 17. Orbitline triages findings and remediates all critical and high findings before M4. Orbitline also completes the Client's HIPAA security risk assessment questionnaire for the application, covering encryption, audit logging and access control.

7.3 Audit logs of every member-record view must be retained for 6 years and be exportable for compliance review.

## 8. Acceptance

8.1 Each milestone is accepted when the Client's product owner signs the acceptance form, or 5 working days pass without written rejection.

## Appendix A: Integration notes

A.1 Claim and member data are read in near real time from the Client's Epic system through its FHIR R4 API (resources: Patient, Coverage, Claim, ClaimResponse, ExplanationOfBenefit). Orbitline builds and owns the integration layer, including SMART Backend Services authentication, paging, retry and mapping to the portal data model. Expect FHIR payload variance between Epic environments.

A.2 Provider claim submissions are posted back to Epic as FHIR Claim resources; failures must queue and retry without data loss.

A.3 Explanation-of-benefits PDFs are generated by the Client's existing document service; Orbitline calls its REST endpoint and does not build PDF generation.
