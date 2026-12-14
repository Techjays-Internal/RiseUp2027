# Warranty Claims Triage - Kickoff Call Notes
Date: 2026-09-14
Attendees: Dana Whitfield (Director, Service Operations, Best Buy), Marcus Oyelaran (Senior Manager, Cloud Platform, Best Buy), Priya Raman (Techjays), Tom Keller (Techjays)

- Dana described the current process: claims arrive from stores and the web portal and are sorted by hand by a team of 22 analysts.
- Average time to first triage decision is about 3 days; Dana wants this under 4 hours.
- Goal: automatically classify each claim as approve, deny, or escalate to a human reviewer.
- Scope for phase 1 is laptops and tablets only. Other categories come later.
- Roughly 9,000 claims per week are received across these categories.
- Marcus stated that all claims data must stay inside Best Buy's Azure tenant. No data may be sent to outside services.
- Because of this, the model must be hosted inside the client's cloud environment.
- Claims are currently stored in an Azure SQL database; images of damaged devices are in Blob storage.
- Dana wants a pilot running by end of January 2027.
- Human reviewers must keep final say on all denials.
- Open item: Dana to find out who owns the claims policy rules.
- Next call scheduled for 2026-09-28.
