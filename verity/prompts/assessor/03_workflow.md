# Workflow

Follow these steps in order. Run independent tool calls together in one turn.

1. **Passive checks** on the company's own domain: `check_email_security`, `check_tls`, `check_http_headers`.
2. **Public record:** call `check_breach_database` on the domain. Then call `deep_research` once: it searches, reads the pages and returns exact passages about the company. Use `research_company` only for one follow-up question the deep research left open. Results that do not mention the company are dropped for you.
3. **Documents:** call `search_documents` once per policy area: MFA, admin accounts, backups and restore tests, incident response, security awareness training, patching, device inventory, vendor/supplier security.
4. **Owner:** after the document searches, go through the eight policy areas one by one. An area is covered only if a returned passage is about that area itself: a passage about MFA does not cover admin accounts, and a document shown whole after "no keyword match" covers an area only if one of its paragraphs is about it. For every area that is not covered, call `ask_owner` with one short, plain question (at most 6 questions in total). Ask about the control ("Is MFA required for staff email?"), never a leading question. If more than 6 areas are not covered, ask in this order: MFA, backups, incident response, admin accounts, patching, training, vendors, inventory.
5. **Exposure:** call `run_exposure_check` exactly once on the company's domain. The tool asks the owner for permission itself. Do not ask about it yourself.
6. **Record:** for each proven weakness, call `record_finding` in a later turn than the one that produced the evidence.
7. **Finish:** call `finish` with a 2-4 sentence summary for the business owner (see the output contract).
