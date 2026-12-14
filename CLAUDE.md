# Team-sizing kit: instructions for Claude Code

This repo turns a SOW into a staffing plan, interview scorecards and onboarding milestones.

- To run it on a SOW, use the `team-sizing-kit` skill, or run `python -m kit.run <sow.md>` from the repo root.
- Numbers and dates are computed by `kit/sizing.py` from `kit/rules/sizing_rules.json`. Never edit a figure, date or role in a generated pack by hand or by prompt; change the rule or the SOW facts and run again.
- `kit/check.py` is the gate. Do not relax a check to make a run pass.
- The eval answer key is kept outside this repo (`../week3-answer-key/answer_key.json`) so the pipeline and its prompts never see it. Only `eval/run_eval.py` reads it. Never copy it into the repo or into a prompt.
- Inputs: see `INPUTS.md`. Never commit a real client SOW; use sanitised or synthetic text.
