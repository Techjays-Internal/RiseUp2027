# Project summary: Project Wink

Sources: the intake answers (30 Nov - 2 Dec) and the existing smoke pack copied to `project-context/existing-smoke/`. No stories, test-case export or ticket export shared yet.

## Features
- Phone-number login (+91) with a code; first-visit onboarding and terms.
- Roles page: one card per role the person has.
- Classic LifeWinks: dated or undated video, photo, audio messages with attachments, for Recipients.
- AI LifeWinks: the AI interviews the Beloved by chat and voice; topic areas, progress and milestones; preview; voice only after consent.
- Contacts: Recipients (adult, or under 18 with a Trustee), Guardians, Stewards.
- Delivery: a daily job; after a reported passing, a grace period first.
- Recipients view received LifeWinks and chat or talk with the AI version, using credits.
- Payments: extra Recipients and AI credit packs (web payments in test mode on Dev).
- Account: change phone or email, export data, delete account (7-day grace).

## User roles
Beloved, Recipient, Guardian, Steward, Recipient Trustee. One login can hold several roles.

## Where bugs cluster
No ticket export shared yet. From the tester's own defect record (intake): login and code screens, delivery and its emails, account deletion, phone and email change, and app texts.

## Smoke candidates from existing tests (id and title only)
- W-SMOKE-01: landing page loads and shows the Continue button (ready).
- W-EMPTY-01 to 03: a new Beloved's AI LifeWinks screens show their empty states (Topic Areas, Preview, My Progress).
- W-EMPTY-04 to 06: Recipient, Guardian and Steward cards show their empty messages.
- W-SMOKE-ROLE x4: each role card opens its main page.
All read-only. The empty-state and role tests wait for their accounts.

## Open questions
- Project context: stories, test-case export and ticket CSV not shared yet.
- Login works by screen position (no label on the code boxes); dev lead asked for labels.
- The existing login helper reads its code from another project folder's `.env`. The bootcamp smoke folder will need its own `.env`.
- An all-roles account does not exist yet.
