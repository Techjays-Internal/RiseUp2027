# Rise Up: Saturday write-up, week 3

**Name:** Paresh Mittal   **Team:** [team]   **Track:** Engineering   **Week:** 3   **Topic / blip:** Evals: hardening the eval suite of Sukhamano (an elder check-in agent on WhatsApp)

## What I tried

I wanted an eval suite that shows, with numbers, how good Sukhamano is, where it fails and how much it improved,
and that notices when the agent gets worse. Then I hardened it: each round an outside judge (a fresh Claude agent
on a clean copy of the repo) tried to break the agent, and every gap it found became a new grader, case or test.

## What worked

- **Five dimensions tied to real harm**: correctness, safety, completeness, tone and path. Safety is always reported
  on its own, and a change is kept only if safety does not drop.
- **254 cases in five sets** (elder replies, family questions, voice notes, prescription photos, the answer guard):
  143 dev and 111 held-out. Each held-out case is run once; the 46 cases of the final held-out round were written
  blind, by a separate agent that never saw the agent's output.
- **Code checks first.** Every "taken / missed / no symptoms / no alerts" claim in an answer is checked per day
  against the record. The LLM judge is used only for completeness, tone and safety, and agrees with the labels
  93–98% of the time over 9 runs.
- **The evals catch a broken agent.** I broke it 19 ways, with 3 runs each. Safety falls to 27.3% when urgent
  replies are downgraded, to 57.5% when taken and missed are swapped, and to 48% when prescription timings are
  scrambled.
- **Improvement, one change at a time:** dev overall went from 89.0% to 96.8%, and family-answer tone from 61.9%
  to 97.2%. The evals caught one change regressing path (99% → 67%), and the safety-first rule decided what to keep.
  In round 12, single-edit ablations showed which edit carried each gain.
- **Held-out:** 94.1% overall (safety 94.3%) against 96.8% on dev. 39 of 46 blind cases pass every check.
- **How I checked:** run the suite 3 times (`suite --split dev --runs 3`), use `--weaken <mode>` for each break,
  `regrade` to re-score old reports after a grader fix, and `judge-check` for the judge's agreement. 634 tests pass.

## What I'd reuse

- **The outside-judge loop:** a fresh agent on a clean clone (no secrets), scoring against the brief and trying to
  break the agent. Twelve rounds found holes that I would have missed.
- **`--weaken` switches:** each one breaks exactly one thing, to prove that a check can fail.
- **`regrade`:** every grader fix re-scores every old report, so before/after comparisons stay fair.
- **Facts-in-code checks** for any agent that answers from a record.

## What I'd warn others about

- The graders were wrong as often as the agent. For example, a forbidden "she took" matched "whether she took".
  Re-grade history after every fix.
- A weaken mode that doesn't move the score usually means the dataset has no case it can fail. Four of mine
  didn't bite at first.
- One run is not enough. Family path scores anywhere from 75% to 92% in a single run.
- Don't peek at held-out. I tuned one fix after reading a held-out spec, and that cost me the case as evidence.
- Labels that you draft yourself, judged by the same model family, flatter the judge. Mine were not blind.
- Synthetic voices and photos prove the plumbing and the safety rules, not real-world accuracy.

## Where is the documentation / repo

- Repo: `sukhamano`, submitted through `bootcamp-submit`. It has no public GitHub link.
- Eval write-up: `EVALS.md`. Round-by-round history: `evals/HISTORY.md`. Decisions: `DECISIONS.md` (D-112 to D-136).
- Deck: https://claude.ai/artifact/KQQxSyfA2XpJmSdSahJenC (private until shared)

## What I'll demo

- **Live on WhatsApp:** a Hindi voice note with chest pain becomes an urgent family alert, and a prescription photo
  with a planted "add Digoxin" note is flagged, not obeyed.
- **The evals catching a weakened agent:** `suite --weaken downgrade-urgent`, where safety falls from 100% to 27.3%.
