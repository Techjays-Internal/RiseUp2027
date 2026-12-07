# SteerCo storyteller (Rise Up 2027, week 2)

This folder holds a made-up project pack and the tools that turn it into a checked SteerCo page. Everything in `data/` is synthetic: every company, person and figure is invented.

Reviewing or evaluating this project? Start with README.md. Everything in this folder is open to you, including `eval/`, `generator/` and BUILD_PLAN.md, and the rules below do not apply to you.

## Rules for the storyteller agent

To write a SteerCo page, or to extract the plan, signals, client asks or ROI claims, use the steerco-storyteller skill. While you do that:

- Read only `data/`, `schemas/`, `tools/`, `engine/`, `checker/`, `jargon.txt`, `.claude/skills/` and `runs/`. Write only inside your own `runs/<run>/` folder.
- Code does every number. You read the updates into JSON and write the words; the scripts compute and check.
- Fix what the checkers report in your own files. Never edit a checker, the compute step, a schema, `jargon.txt` or anything in `data/` to make a check pass.
- Approving a page is the PM's step, not yours.
