# Risk log — Lumen Credit Union (internal, delivery)

Status: **Amber going Red**

- Native apps: not in our platform. A separate mobile project would cost more than the whole portal. Account director says the customer is already quoting the app to their board.
- CoreLedger sync: no standard connector. Custom integration needed. Our platform does batch, not real-time. Real-time depends on CoreLedger events, which they do not publish.
- Branding: logo and colours are supported. Custom typefaces and layout changes are professional services.
- Canada hosting: we only host in US and EU. Not possible for this contract without a new region.
- 24/7 phone: not offered. Lost-card incidents would go through the card provider, not us.
- Partner API: we cap API calls by contract. Unlimited is not in the model. Finance rejected it.
- Timeline: 30 days is not achievable with discovery alone. Realistic is 12 weeks with custom integration.
- 99.99% uptime: above our standard tier. Premium tier and architecture review required first.

Recommendation: do not sign the current SOW. Re-scope to phase 1 (web portal, Okta SSO, CSV export, standard API) with the rest as separately estimated change requests.
