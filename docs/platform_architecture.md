# Acme Platform — Architecture and Delivery Reference (fictional)

Owner: Delivery Engineering · Version 2026.12 · Mirrors `config/reality_base.json`

Use this document to answer "can we actually build this?" before a commitment reaches a SOW.
If this document and the reality base disagree, the reality base is the one the tool uses, so raise it with the owner.

## 1. Core platform
- Multi-tenant SaaS: order, customer, inventory and scheduling modules.
- Responsive web app. **No native iOS or Android apps.** A custom mobile build is a separate project with its own estimate.
- Offline mode: **not available.** The web app needs a connection.

## 2. Identity and security
- SSO via SAML 2.0 and OpenID Connect (Okta, Azure AD, Google Workspace): **supported**.
- Encryption in transit (TLS 1.2+) and at rest (AES-256): supported.
- Data residency: **US and EU regions only**. UK, Canada, Brazil, Australia and other regions: not available.

## 3. Integration
- Public REST API and outbound webhooks: **supported**. Rate limits are contract-defined; no unlimited API tier.
- CSV import and export for standard entities: **supported**.
- ERP sync (SAP, NetSuite): **scheduled batch every 15 minutes**. True real-time requires a per-ERP connector, which is a separate estimate.
- Core banking or ledger integration: **not a standard connector**. Treat as custom integration.

## 4. Reporting
- Configurable dashboards from prebuilt widgets: supported.
- Fully custom charts or report layouts: **professional services**, estimate required.
- White-label branding (logo and colours): supported. Custom fonts and layout changes: professional services.

## 5. Data migration
- Scripted migration toolkit. Effort depends on source system, record volume and history depth.
- **Rule:** no migration commitment without a data profiling step, a years-of-history cut-off, and an agreed record count.

## 6. Service levels and support
- Standard SLA: **99.9% monthly uptime**. Anything higher needs a premium tier and an architecture review before any commitment.
- Support: email and chat **24/5** (Mon–Fri business hours). P1 incidents get 24/7 pager response. **No phone line.**
- Hypercare: 2 weeks standard after go-live.

## 7. Commercial and delivery policy
- **No unlimited tiers.** Users, records and API calls are capped by contract.
- Integration projects under **8 weeks are not standard**. Any date commitment needs a delivery estimate first.
- Standard delivery phases: discovery (2 weeks), build, UAT, go-live, hypercare.

## 8. Known past issues
See the `past_issues` section of `config/reality_base.json` for the lessons behind these rules.
