---
name: team-sizing-kit
description: Turn a SOW (Markdown or text) into a staffing plan, role-specific interview scorecards and onboarding milestones, with every role and question traced to a SOW clause. Use when a PM asks to size a team, plan hiring or prepare interviews for a new project from its SOW.
---

# Team-sizing kit

1. Ask for the SOW file path if not given. Check it against `INPUTS.md` (start date, phase table, clause numbers). If the SOW is a PDF or Word file, ask the PM to paste it into a `.md` file first, with names and rates removed.
2. Run from the repo root:
   `python -m kit.run <path-to-sow.md>` (add `--model haiku` for a cheaper run).
3. If it fails, show the last failed checks from the error message; do not edit the checks.
4. Open `runs/<sow-name>/team-sizing-pack.md` and give the PM a short summary:
   - status (READY FOR REVIEW or NEEDS INPUT) and any open questions;
   - total person-weeks against the SOW estimate, and the budget flag if any;
   - roles to fill, with start and interview-by dates;
   - what was deliberately not staffed, and why.
5. Remind the PM that the pack is a draft until the delivery manager signs the approval line. Do not send it anywhere.
