# Architecture review: Kestrel warehouse portal (delivery)

- Identity: SSO supported for all tiers.
- Integration: REST API available. Warehouse stock feed runs as a batch every 15 minutes.
- Reporting: standard reports and CSV export. Custom dashboards are partly supported: templates only.
- Hosting: US and EU regions only. Asia-Pacific hosting is not available.
- Mobile: no native apps. Browser access only.
- Standard SLA: 99.9 percent. Standard go-live needs at least 8 weeks.
