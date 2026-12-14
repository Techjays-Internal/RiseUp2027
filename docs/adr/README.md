# Architecture decision records

Each record explains one decision: the context, what we chose, what it costs, and what we
turned down. They follow a light [MADR](https://adr.github.io/madr/) shape; start a new one
from [0000-template.md](0000-template.md) with the next free number.

Records are not edited after the fact to change their decision. When a decision changes, add a
new record and mark the old one "Superseded by" (or "Amended by", when only part of it
changed). Records 0006 and 0008 were drafted alongside the uplift and changed by 0012 before it
merged; their text was corrected to describe what was built, and each names the record that
changed it.

| # | Decision | Status | Implemented in |
|---|---|---|---|
| [0001](0001-adk-fastapi-and-a-web-app.md) | Google ADK behind a FastAPI server, with a web app | Accepted | 0.1.0 |
| [0002](0002-adk-compat-shim-and-adk-pin.md) | Run gemini-4-live on ADK's newer live protocol with a shim, and pin ADK 2.16.0 | Accepted | 0.1.0 |
| [0003](0003-the-model-sees-the-database-counts.md) | The model sees, the database counts | Accepted | 0.1.0, extended in the uplift |
| [0004](0004-blocking-tools-and-one-plate-lookup.md) | Blocking tools and one lookup for the whole plate | Accepted | 0.1.0 |
| [0005](0005-fooddata-central-matching-rule.md) | FoodData Central matching rule | Accepted | 0.1.0 |
| [0006](0006-privacy-and-network-defaults.md) | Privacy and network defaults | Accepted, amended by 0012 | 0.1.0, extended in the uplift |
| [0007](0007-voice-first-sessions-optional-camera.md) | Voice-first sessions with an optional camera and re-estimates | Accepted | the uplift |
| [0008](0008-per-user-memory-of-eating-habits.md) | Per-user memory of eating habits | Accepted, amended by 0012 | the uplift |
| [0009](0009-proactive-nudges-with-a-governor.md) | Proactive nudges decided by rules, limited by a governor | Accepted | the uplift |
| [0010](0010-guardrails-in-code.md) | Guardrails in code on top of the prompt | Accepted | the uplift |
| [0011](0011-evals.md) | Evals: offline matching in CI, live policy and recognition, synthetic plates | Accepted, amended by 0014 | the uplift |
| [0012](0012-server-issued-user-ids-and-no-secrets-in-urls.md) | Server-issued user ids, and no secrets in URLs | Accepted | the uplift |
| [0013](0013-run-budget.md) | A run budget for every session | Accepted | Week 2 |
| [0014](0014-evals-judge-and-model-swap.md) | Week 3 evals: a held-out split, a pinned LLM judge, a pass bar and a model-swap test | Accepted | Week 3 |

"The uplift" is the work listed under `[Unreleased]` in [CHANGELOG.md](../../CHANGELOG.md). It
started from the contracts in [the uplift plan](../superpowers/plans/2026-12-04-uplift.md), a
historical record; [docs/architecture.md](../architecture.md) and the code describe what was
built.
