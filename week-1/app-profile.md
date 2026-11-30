# App profile: Project Wink
- App: messages (video, photo, audio) for loved ones, delivered on a date or after a passing, plus an AI version of the user for chat and voice · Type: web (Flutter web on Dev; Android and iOS outside week 1)
- Users and roles: Beloved, Recipient, Guardian, Steward, Recipient Trustee (one login can hold several roles)
- Critical journeys:
  1. A Beloved creates a Classic LifeWink for a Recipient (log in → Create → occasion → message and media → Save). Why: it is the core product. If creating fails, nothing exists to deliver later.
  2. A Guardian reports the passing, and the LifeWinks are delivered (Guardian → "My Beloved has Passed" → grace period → 18:30 delivery job → Recipient receives the LifeWinks and the email). Why: this is the promise customers pay for. A failure is invisible to the Beloved, who has passed, and a lost message cannot be sent again.
  3. A Recipient opens a delivered LifeWink and uses the AI LifeWink chat and voice (email link or login → View Received LifeWinks → open → AI chat and voice). Why: it is the moment the family actually receives the value. A broken link or a failed AI reply happens at the most emotional time.
- Smoke scope: the read-only start of each journey (pages open, lists and empty states show). Creating, reporting a passing and AI runs write data or cost money: only with the DM's write list, or outside smoke.
- Test environment: yes, Dev, no VPN · Accounts: a bootcamp-only QA number from the Dev block; 3 needed (Beloved A, Beloved B, all-roles person); all-roles account not built yet · API: no docs (calls from the code and the GraphQL schema)
- Login: phone (+91) and the fixed Dev code; no captcha, no SSO → the code boxes have no label, so the existing helper types by screen position; session saved and reused
- Where tests live: the bootcamp smoke pack in smoke-tests on the laptop; QA/Bootcamp branch in the QA repository asked for Friday's CI. The existing web pack is in the QA repository on GitHub (branch QA/Web-2026), on this laptop only: the web/ folder and the CI workflow (web-tests.yml) are written but not committed or pushed yet.
- Open: requests 1-3 not sent yet (planned Thu 3 Dec); semantics labels; API docs; data reset; delivery job on demand; real data on Dev; CI owner and signal; CI secret; repository branch; all-roles account
