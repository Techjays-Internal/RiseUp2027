# Case 3: messy and conflicting inputs (JUR and TOY)

Skill: plays-and-traps. Deliberate problems in the inputs:
- projects.csv row JUR: actual_golive blanked (changed from the sample data for this case).
- projects.csv row TOY: team_size set to 9, while the role counts add to 7 (changed for this case).
- Already in the sample data: JUR prod_defects_escaped blank, TOY client_csat_5pt blank, JUR-R-035 blank date, TOY-R-005 and TOY-R-023 blank record_type, TOY-R-023 non-ISO date.
- Closure report for TOY not provided. The JUR closure report is provided.

Prompt as typed:

> Here are closure files from 2 past projects: projects.csv, records.csv and one closure report (the other project has none). Use the plays-and-traps skill to find the winning plays and early failure traps a new PM should know about. Follow every rule in the skill and end with the review section.
