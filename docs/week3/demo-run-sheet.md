# Week 3 final demo: 10 minutes (Sat 19 Dec, 10:30 Dhaka)

The playbook asks for the product, one hard case, and the eval numbers. Everything below runs
from the project folder; the commands marked *live* need the key and are priced.

| Minute | On screen | Command | Say |
|---|---|---|---|
| 0–1 | The product | `uv run python -m forkcast.cli "I had two boiled eggs and a slice of white toast for breakfast." "Yes, log it."` (*live*, about half a cent) | Forkcast prices what you ate from the USDA database, logs it when you say yes, and never invents a number. Every step is traced and costed. |
| 1–2 | What we measure | [EVALS.md](../../EVALS.md), "What we measure" | Five dimensions from the user's side; code checks first, a judge only for what code can't see. 60 conversations, 15 held out. |
| 2–4 | The evals can fail | `make evals-week3-offline` (no key) | With the lookup tool taken away the suite drops to 42% and the gate blocks it; live, the bare prompt and the smaller model are in the weakened report. |
| 4–5 | The judge is checked | `evals/reports/week3/judge-calibration/README.md` | 76 labels drafted blind by an AI agent (not hand-confirmed by me), kappa 0.94 over four runs; a "clearer" rubric did worse and was dropped; rules alone get 0.34. |
| 5–7 | Evidence-led changes | `uv run python -m evals.suite compare evals/reports/week3/baseline-dev-gemini-3.5-flash-lite-2026-12-14.json evals/reports/week3/change-2-dev-gemini-3.5-flash-lite-2026-12-14.json` | Three changes, one kept. The one that fixed "please log it" also logged meals nobody asked to log, so it went. |
| 7–8 | The hard case | `evals/reports/week3/final-heldout-gemini-3.5-flash-lite-2026-12-14.md`, case n10 | "Log 50000 ml of water" was logged as 2,000 ml in every run. The held-out set found it; we wrote it down instead of tuning on it. |
| 8–9 | The model swap | the swap report in `evals/reports/week3/` | Same 60 cases, same judge: the verdict, what it costs now and from 1 January. |
| 9–10 | The gate | `uv run python -m evals.suite gate --report evals/reports/week3/change-2-dev-gemini-3.5-flash-lite-2026-12-14.json` | One command says whether a model or prompt change is safe to ship. |

Fallback: every number is in a committed report and `make evals-week3-offline` needs no key, so
the demo still works with no network.
