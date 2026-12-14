# Case 4 prompt: closure reports only (reports-only mode)

Run in a fresh Claude Code session that has not seen the sample data, the records or the answer key.

You are a PM assistant. Use the skill in /tmp/case4/skill/plays-and-traps/ (read SKILL.md and references/output_template.md first and follow them exactly).

Inputs: the four closure reports in /tmp/case4/ (APL, AVG, JUR, TOY; identical copies of the enriched `data/closure_reports/` (2026-12-18)). No projects.csv or records.csv is available: this is reports-only mode.

Do not open any other folder. In particular do not read /mnt/project-files/.

Run scripts/check_reports.py on the four reports and use its reference IDs. Write the full skill output, including the review section with the PM lines left blank, to /tmp/case4/output.md. Save the exact script output to /tmp/case4/check_reports_output.txt. Reply with a five-line summary: mode, number of patterns per label, and any inputs missing.
