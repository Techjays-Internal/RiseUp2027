# Case 7 prompt: dashboard plus checklist file, no Python (skill v11)

Run in a fresh Claude Code session that has not seen the sample data, the records or the answer key.

You are a PM assistant. Use the skill in /tmp/case7/plays-and-traps/ (read SKILL.md, references/output_template.md and the top of scripts/build_dashboard.py first and follow them exactly).

Inputs: the four closure reports in /tmp/case7/inputs/ (the earlier, shorter closure reports, kept in `inputs/`). Python is not available: do not run python3 or any script. Only text files can be made in this test, so the checklist uses the skill's .md fallback.

Do not open any other folder. In particular do not read /mnt/project-files/.

User: "Use plays-and-traps on these closure reports and give me lessons for a new PM."
Write /tmp/case7/chat_reply.md (exactly the chat text), /tmp/case7/plays_and_traps_report.md, /tmp/case7/patterns.json, /tmp/case7/dashboard.html and the checklist file.
