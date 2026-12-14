Read the SOW below and return ONE JSON object with exactly these keys:

{
  "sow_id": "<given below>",
  "project_name": "...",
  "start_date": "YYYY-MM-DD (the project start date; it is a Monday)",
  "hours_per_person_week": 40,
  "budget_hours": <number or null if the SOW gives no effort estimate>,
  "status": "ready" | "needs_input",
  "phases": [{"id": "P1", "name": "...", "start_week": 1, "end_week": 2, "milestone": "milestone text or empty"}],
  "stack": [{"id": "S1", "name": "...", "area": "frontend|backend|mobile|integration|data|infra|security|qa|other", "source_clause": "2.3", "quote": "exact words from the SOW"}],
  "workstreams": [{"id": "W1", "title": "...", "role_family": "<one of the roles below>", "complexity": "S|M|L", "phases": ["P2", "P3"], "stack_ids": ["S1"], "source_clause": "2.1", "quote": "exact words from the SOW"}],
  "excluded": [{"id": "X1", "item": "...", "would_need_role": "<role or null>", "reason": "out_of_scope|later_phase|client_owned|third_party_owned", "source_clause": "6.4", "quote": "exact words from the SOW"}],
  "open_questions": [{"id": "Q1", "topic": "...", "question": "...", "blocks": ["<roles this blocks>"]}]
}

Roles (role_family): delivery_manager, tech_lead, frontend_engineer, backend_engineer, mobile_engineer, integration_engineer, data_engineer, qa_engineer, security_engineer, devops_engineer, ux_designer, ml_engineer, bi_analyst, platform_admin.

Rules:
1. Read the whole SOW, including assumptions, compliance, quality sections and appendices. Work the supplier must do is often stated there, not in the scope section.
2. The supplier is the company that delivers the work under this SOW (named in its header, for example as the party providing services). A workstream is a body of work the supplier must do. One workstream per distinct body of work. Use:
   - integration_engineer for building and owning connections to another organisation's system or data feed (APIs, FHIR, message streams);
   - data_engineer for migrating or loading historical data (ETL);
   - security_engineer for penetration-test remediation, security questionnaires and compliance controls the supplier must deliver;
   - devops_engineer for infrastructure as code, CI/CD, release pipelines and monitoring;
   - qa_engineer for testing work the SOW names (accessibility, device testing, field pilots, load tests can also sit with QA or the owning engineer);
   - delivery_manager and tech_lead for the governance roles the SOW asks for.
3. Phases: list every phase in the SOW's phase table, with week numbers as written. A workstream's phases are the phases in which that work is done, judged from the milestones and clauses (for example, dress rehearsals in Build 2 and a production load in Week 19 mean two phases).
4. Complexity: S = a small or part-time slice (configuration, documentation, a one-off task, a few endpoints); M = a normal stream of work for one person across its phases; L = large or hard work needing more than one person or a senior specialist (real-time integration with an external system, offline sync with conflict handling, high-volume data migration, two portals in one phase).
5. Excluded: anything the SOW says is out of scope, a later phase, owned by the client, or done by a third party. Record it with the role it would have needed. NEVER also create a workstream for it.
6. Stack: every named technology, standard or platform the supplier works with. Set status to "needs_input" ONLY when a core choice is undecided: the main language or framework, the hosting platform, or (for AI work) the model provider. Then list nothing for it and add an open question for each undecided core item. A smaller unnamed tool (which CI/CD service, which load-test tool, which local database) does NOT make the status needs_input: keep status "ready" and add it as an open question.
7. Even when status is "needs_input", still return the workstreams you can see (with role families only, no invented stack) so a provisional plan can be drawn.
8. quote: copy 8 or more consecutive words exactly as written in the SOW (you may drop ** markdown). source_clause: the clause number as written ("2.7", "6.2", "A.1"), or "3" for the phase table, "4.1" etc.
9. If the SOW gives effort in person-hours, put it in budget_hours.

Return only the JSON object.

sow_id: {sow_id}

SOW:
<<<
{sow_text}
>>>
