Below are the extracted SOW facts and the staffing plan computed from them. Return ONE JSON object:

{
  "sow_id": "{sow_id}",
  "scorecards": [
    {"role_family": "<a role in the plan>",
     "competencies": [
       {"name": "...", "must_have": true, "stack_ids": ["S1"], "workstream_ids": ["W1"], "source_clause": "2.1",
        "question": "an interview question tied to this project's work",
        "anchors": {"one": "...", "two": "...", "three": "...", "four": "..."}}
     ],
     "red_flags": ["..."]}
  ],
  "onboarding": [
    {"role_family": "<a role in the plan>",
     "steps": [{"when": "day_1|week_1|week_2|day_30", "outcome": "...", "evidence_of_done": "...", "ref": "P2 or W3"}]}
  ]
}

Rules:
1. Exactly one scorecard and one onboarding entry for EVERY role in the staffing plan, and for no other role.
2. 3 to 7 competencies per scorecard; 2 to 4 of them must_have. Each competency lists the workstream_ids it serves (workstreams of that role; governance roles may cite any workstream) and the stack_ids it tests (only ids from the facts; empty if none). source_clause is a clause from one of those workstreams or stack items.
3. Together, the scorecards must test every stack item at least once, in the role whose workstreams use it.
4. Questions are specific to this project (name the system, standard or constraint), not generic.
5. Anchors: one = does not meet, two = partly meets, three = meets the bar for this project, four = exceeds. Each anchor describes an observable answer ("names X and explains Y"), not an adjective ("good", "strong").
6. Do not add competencies for excluded items (they are listed in the facts). Do not name any technology that is not in the facts' stack. If the plan status is "needs_input", keep competencies technology-neutral and add a red flag or competency only about what is known.
7. Onboarding: steps for day_1, week_1, week_2 and day_30 at least. Each step has a concrete outcome and the evidence that shows it is done, and refs a phase id (P#) or one of that role's workstreams (W#). Do NOT write calendar dates or week numbers: the code adds dates.

Return only the JSON object.

FACTS:
{facts_json}

STAFFING PLAN:
{plan_json}
