# Latest Claude models: what's new, cost, and performance

## Summary
The newest launch I found is **Claude Haiku 5.5** (7 Oct 2026). Anthropic calls it its cheapest, fastest and most capable small model, and it is the cost-effective option [1]. It follows **Opus 5.5** (22 Sep 2026) and **Sonnet 5.5** (28 Sep 2026) [3]. Anthropic's docs also list higher-tier "Claude Fable 5.2" and "Claude Mythos 5.2" models, but I couldn't confirm their details or prices [2][4]. I didn't check for anything released after early October, so there may be newer news.

## Cost-effective launches
- **Haiku 5.5**
  - **Price:** $0.10 input / $0.50 output per million tokens for prompts up to 100K tokens. Above 100K it is $0.50 / $2.50 [4].
  - **Savings:** Anthropic says it costs about 75% less to run than Haiku 4.5 on average, and 90% less for prompts up to 100K [1].
  - **Best uses:** summaries, compaction, classification, database queries, subagents, live customer support and browser use [1].
  - **Weakness:** it is not suited to complex agentic coding [1].
- **Sonnet 5.5 cache reads halved:** they now cost $0.10 per million instead of $0.20. Anthropic says this makes Sonnet roughly 20% cheaper on most agentic work [1].
- **New monthly API credits:** Max users get $100, Ultra $200, and Team up to $500 pooled [1].

## Comparison
Haiku and Sonnet figures are from Anthropic. Opus figures come from a third-party summary, and Haiku 5.5's 1M context and 128K output are from the docs overview [1][2][3][4].

| Model | Price per M tokens (in/out) | Selected benchmarks |
|---|---|---|
| Haiku 5.5 | $0.10 / $0.50 (up to 100K prompts) | Terminal-Bench 4.0: 39.2%. OSWorld 2.1: 72.4%. Humanity's Last Exam with tools: 57.4% [1] |
| Sonnet 5.5 | $2 / $10 | Terminal-Bench 4.0: 70.6%. OSWorld 2.1: 80.1–83.9% (two sources differ). Humanity's Last Exam with tools: 64.5% [1][3] |
| Opus 5.5 | $4 / $20 | Terminal-Bench 4.0: 66.4%. OSWorld 2.1: 81.8%. Humanity's Last Exam with tools: 67.7%. Artificial Analysis Intelligence Index: #1 [3] |
| Older: Opus 4.1 / Opus 4 | $15 / $75 | Much pricier and now superseded [4] |
| Older: Sonnet 4.5 | $3 / $15 | Superseded [4] |

Haiku 5.5 also beats OpenAI's GPT-6 Luna on Anthropic's published benchmarks. Examples are Terminal-Bench 4.0 at 39.2% vs 16.4% and OSWorld at 72.4% vs 48.9% [1]. That comparison comes from Anthropic itself.

## Cost-effectiveness takeaways
- **Per-token price is not per-task cost.** Sonnet is half Opus's per-token price, but Artificial Analysis found it used about 60% more output tokens at max effort. At max effort its cost per task was $7.67 vs $5.98 for Opus, so Sonnet was about 28% more expensive [3]. At lower effort or on well-scoped jobs, Sonnet should be cheaper. The source estimates it at roughly 55–85% of Opus's cost [3].
- **Haiku 5.5** is the clear value pick for high-volume, simple work. It is roughly 20 times cheaper than Sonnet per input token. Its agentic coding is much weaker: Terminal-Bench 39% vs 71% for Sonnet [1].
- **Sonnet 5.5** suits everyday coding and documents. **Opus 5.5** is stronger for complex, open-ended work and factual recall (66% vs 54% accuracy on Artificial Analysis's factual-knowledge test) [3].
- **Batch API** gives 50% off. **Prompt caching** cuts cached input costs sharply [3][4].

## Caveats
- The docs pages I fetched had model names stripped from the pricing tables, so I couldn't reliably map the $8/$40 and $10/$50 rows to Fable/Mythos 5.x. I have left those out.
- Benchmark numbers are mostly vendor-reported. Effort settings differ between runs, so rows aren't always like-for-like [3].
- One third-party article supplied the Opus and independent-benchmark data [3]. I did not verify it against Anthropic's own Opus or Sonnet launch posts.

## Sources

1. [Introducing Claude Haiku 5.5](https://www.anthropic.com/claude-haiku-5-5)
2. [Models overview](https://docs.claude.com/en/docs/about-claude/models/overview)
3. [Sonnet 5.5 vs Opus 5.5: Benchmarks & Cost Per Task (2026)](https://codersera.com/blog/claude-sonnet-5-5-vs-opus-5-5-2026/)
4. [Pricing - Claude Platform Docs](https://platform.claude.com/docs/en/about-claude/pricing)
