# The review contract

The review is what the engineer approves. infra-pilot renders it deterministically from the run
(`internal/report`: `review.md`, `review.html`, `infra-pilot show <app> --section summary`); the
AI writes only the "AI risk review" part, and code overrides it when blocking findings exist.
The full section-by-section template is `skills/infra-review/REVIEW-TEMPLATE.md`.

## The verdict (code, not the AI)
`report.ComputeVerdict` (`internal/report/sections.go`, test `TestComputeVerdict`):

| Verdict | When |
|---|---|
| **NO-GO** | any blocking finding, a control that failed to run (`error`/`failed`), a blocked plan, or the AI recommends `do_not_approve` |
| **GO WITH CONDITIONS** | advisory findings, accepted risks (risk register), values a person must fill, AI `approve_with_caution`, or the controls did not run |
| **GO** | none of the above |

The verdict line lists its reasons ("GO WITH CONDITIONS: 16 accepted risks (risk register);
1 advisory finding"). The AI cannot lift a NO-GO; approval of a blocked plan is refused in code.

## Sections, in order
1. **Header and verdict**: app, environment, run, target, plan fingerprint, cost estimate.
2. **Plan**: counts by action and resource type; every destructive change by address.
3. **Automated controls**: per-tool status; blocking, accepted (with the register reason),
   advisory findings.
4. **AI risk review**: risk, recommendation, summary, key changes, concerns (each grounded in
   the input: `area` copied verbatim; `internal/prompts/review.md`), rationale.
5. **How this environment differs from dev** (not dev only): setting | dev | this env | why,
   computed by `report.EnvDiff` from the environment profiles; each "why" names the ENV rule
   that enforces it on the plan.
6. **Values to fill**: secret NAMES and the exact command for each (`report.FillCommand`), never
   a value; generated secrets are listed by name as "nothing to fill".
7. **Repo evidence**: spec notes that cite `path:line` (`report.RepoEvidence`).
8. **Not managed by Terraform**: images and packages built by infra-pilot, the state bucket,
   filling manual values (`report.NotManaged`).
9. **Assumptions**: spec notes that state an assumption or an inferred default
   (`report.Assumptions`).

Sections 7-9 appear only when the data exists. Each section is written once (the reference
review this replaces repeated its last four sections).

## When you explain a review to the engineer
- Lead with the verdict line, then the reasons, then what to check by hand.
- Quote numbers from `review.md` / `run.json`; never estimate counts or findings.
- Never state a price you were not given; quote the run's cost estimate and its source.
- Never suggest bypassing a blocking finding; propose the fix.
- End with `infra-pilot apply <app> [--env staging]`.
