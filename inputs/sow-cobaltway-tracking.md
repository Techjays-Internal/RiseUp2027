# Statement of Work No. 1: Cobaltway DriverLink

**Between:** Cobaltway Freight LLC ("Client") and Orbitline Software Pvt Ltd ("Orbitline")
**SOW effective date:** 1 February 2027
**Project start:** Monday 8 February 2027
**Target launch:** Friday 14 May 2027

> Synthetic document written for the Rise Up 2027 bootcamp. Cobaltway Freight, Orbitline and DriverLink are invented. No real client data.

## 1. Purpose

1.1 Cobaltway runs 1,150 trucks on regional routes in the UAE and Oman. Dispatchers phone drivers for location and delivery confirmation, and proof-of-delivery paperwork reaches billing 6 to 9 days late.

1.2 This SOW covers DriverLink: a driver mobile app plus the services behind it, so that drivers receive jobs, capture proof of delivery and share location, and dispatch sees live status.

## 2. In scope

2.1 **Driver app.** A React Native app for Android (primary, about 90 percent of the fleet) and iOS. Drivers receive assigned jobs, navigate, capture proof of delivery (photo, signature, barcode scan) and report exceptions.

2.2 **Offline first.** Drivers lose signal on desert routes for up to 4 hours. The app must work fully offline, queue all captures locally, and sync without duplicates or lost records when signal returns, including conflict handling when dispatch reassigns a job while the driver is offline.

2.3 **Languages.** The app ships in English and Arabic, with full right-to-left layout for Arabic.

2.4 **Backend services.** Node.js 20 services using NestJS, with PostgreSQL 15 and Redis, hosted on Azure (AKS, Azure Database for PostgreSQL) in the Client's subscription.

2.5 **Telematics ingest.** The trucks already carry electronic logging devices from Trakvia. Orbitline consumes Trakvia's position and engine-event stream (about 1,150 devices reporting every 30 seconds) through Trakvia's Kafka feed, normalises it, and exposes live truck positions to the dispatch API. See clause 6.3 for the volume test.

2.6 **Dispatch API changes.** The Client's existing dispatcher web console is maintained by the Client's in-house web team. Orbitline delivers documented REST and WebSocket endpoints for it; the in-house team makes all console changes.

## 3. Phases

| Phase | Weeks | Dates | Milestone |
|---|---|---|---|
| P1 Inception | 1–2 | 8 Feb – 19 Feb 2027 | M1: Architecture and release plan approved, 19 Feb |
| P2 Build | 3–10 | 22 Feb – 16 Apr 2027 | M2: Feature-complete app on internal test tracks, 16 Apr |
| P3 Field pilot | 11–12 | 19 Apr – 30 Apr 2027 | M3: Pilot with 40 drivers in Al Ain depot signed off, 30 Apr |
| P4 Rollout | 13–14 | 3 May – 14 May 2027 | M4: Store release and fleet rollout, 14 May |

## 4. Team

4.1 Orbitline provides a project manager for the engagement and a technical lead from Inception through Rollout.

4.2 Estimated effort is **3,800 person-hours**, at 40 hours per person-week.

## 5. Client responsibilities

5.1 Provide Trakvia Kafka credentials and a test topic by the end of Week 2.

5.2 Cobaltway's data team builds all reporting and BI dashboards from the DriverLink database; Orbitline provides read replicas and a data dictionary only.

5.3 Cobaltway procures and installs all devices and phone mounts. Orbitline has no hardware responsibilities.

5.4 Provide 40 pilot drivers and a depot supervisor for the field pilot.

## 6. Quality

6.1 Orbitline runs automated UI tests on at least 6 real Android devices covering the fleet's three most common handset models, plus two iOS devices.

6.2 Field pilot: Orbitline staff ride along with pilot drivers on at least 3 routes, including one desert route with no signal, and fix pilot defects before M3.

6.3 Before M3, Orbitline load-tests telematics ingest at 3 times the current fleet volume for 2 hours without message loss.

## 7. Release and operations

7.1 Orbitline publishes the app through Google Play and Apple App Store under the Client's developer accounts, and sets up CI/CD (build, sign, distribute to internal test tracks) and backend deployment pipelines on Azure.

7.2 After M4, a separate support agreement covers maintenance. Hosting operations after launch are handled by the Client's IT team.

## 8. Out of scope

8.1 A customer-facing shipment tracking website. Cobaltway plans this for 2028.

8.2 Route optimisation. Cobaltway keeps its current routing vendor.
