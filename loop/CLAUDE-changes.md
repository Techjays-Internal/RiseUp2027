# Rule changes to make in `../CLAUDE.md` before locking (owner's decision)

Replace golden rule 7 with:

> 7. **The agent under test must never see `golden/`** or planted patches. Builders and verifiers of this repo may read and write `golden/`. Explorer and prover see no source; the fixer sees only a copy of the target's source. `src/` never reads `golden/`.

Replace the "How to work" bullets about `PLAN.md` and commit messages with:

> - The order of work is `loop/` (see `loop/START.md`), not `PLAN.md`. Commit as `<step id>: <what>`.
> - Stack: exact pins stay; new packages needed by a loop step or `loop/UI-GUIDELINES.md` are allowed and recorded in `DECISIONS.md`.

Replace the sentence "The plan for this week is in `PLAN.md`. Work through it task by task." with:

> The order of work is the loop in `loop/`.

Replace the bullet about being blocked for more than 30 minutes with:

> - If a step cannot be done, write why in `loop/evidence/<id>/blocked.txt` and stop.
