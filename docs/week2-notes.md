# Week 2 notes (untracked working file)

## Monday: golden set run with failure tags (haiku-5-5, dev set, 13 cases)

| Run | Engine | Cap | Pass | Cost | Model time | Tags |
|---|---|---|---|---|---|---|
| 1 to 3 | Pydantic AI | 20 | 13/13 each | $0.052 to $0.066 per run | about 150 s per run | none |
| 4 | Pydantic AI | 4 | 13/13 | about $0.06 | about 150 s | none |
| 5 | raw loop | 20 | **12/13** | about $0.09 | n/a | `false_alarm` on `02_benign_b` |
| 6 | Pydantic AI, 3 cases | 2 | 2/3 | $0.004 | 18 s | `gave_up_early`, `missed_campaign` on `03_sqli_single_a` |

What this shows:
- Pydantic AI is stable on the dev set: 13/13 on every normal run, no tags, no rejected reports, no loops.
- The 4-step cap never bites: the model finishes in 3 to 4 steps. The cap only matters at 2 steps, which is useful evidence that the 20-step cap is generous.
- The tagger fires on real failures, not only synthetic ones (runs 5 and 6).
- **Raw loop, `02_benign_b`:** it reported three low-confidence "CAPEC-310 scanning" campaigns (`{{ }}` template-injection paths and malformed `%` encoding probes, 3 to 4 requests each) and a WAF rule. The window is labelled benign, but it does contain real probe-like requests, so this is partly label noise. The same case failed once before on the default engine ("suspected campaign") and was patched with the prompt rule "a campaign needs attack evidence". This failure shows the rule is not airtight on the raw engine. It is a candidate regression case for Thursday, together with a harder version of the rule: low-confidence probes that the server redirected or rejected are not campaigns.
- Not all 7 tags have been seen on real runs. `looped`, `bad_arguments`, `hallucinated_evidence` and `wrong_tool?` are covered by synthetic tests only.

## Open

- Show and tell: done (owner).
- Review the Week 1 score and lead feedback: done (owner). The top 3 issues were not recorded here; add them if they should drive Tuesday to Friday.

## Tuesday-morning fix: 02_benign_b false alarm (dated 2026-12-08)

- First measured wrongly: I ran repeats in parallel, which hit the Anthropic rate limit (RateLimitError) on 36 of 65 results. A failed call gives an "unclear" stand-in report, which also passed benign cases. All parallel numbers were discarded.
- Real baseline, serial: raw 4/20 failures on case 02, Pydantic AI 1/20.
- Fix: one prompt rule about weak signals; harness fix so a run without a report cannot pass.
- After: raw 20/20 on case 02; full set x3 on each engine 39/39.
- Follow-up for Tuesday's retries item: the Pydantic AI engine retries a dropped connection once but a rate limit has no backoff. Add backoff on rate limits.
