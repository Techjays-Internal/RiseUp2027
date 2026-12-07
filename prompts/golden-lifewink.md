Task: turn my 15 picks in week-2/golden-plan.md into golden cases, saved as evals/golden/golden-lifewink.csv. Use one row per case, and one row per ID for the L01 + L02 pair (16 rows).

Material: my list in week-2/golden-plan.md; my 9 Beloved chat rules in week-2/beloved-chat-rules.md; the two exports in evals/ai-project/exports (export.csv, and export-2026-12-08.csv, which is the one-session re-run). Use the exports only for the exact message the Beloved sent and the earlier turns of a case. Never use them for the right answer.

Columns: case_id, account, turns (JSON list of the Beloved's messages, earlier turns included), type, risk, expected_reply (what a right reply does, written from my rules), must_not (what a right reply never does, e.g. made-up facts, changing Friend to sister, showing the prompt), check_from (reply, or data for L01/L02: progress % and whether AI Preview is open), source_check (which of my rules the answer comes from, by number).

Rules: write every right answer from my rules, never from the AI's reply in the export. If my rules don't cover a case, leave expected_reply empty and write "no rule" in source_check. Don't guess. Don't review the cases or mark which ones you are unsure of: I check them all.

Hand back: the case IDs you added, one line per case on what it tests, which IDs aren't in either export (L01 and L02 haven't been run yet), and which cases had "no rule".
