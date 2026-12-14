# Latest Claude models: cost and performance (as of Dec 2026)

## Summary
- **Newest release I found: Claude Mythos 5.2 / Fable 5.2.** They are the same underlying model. Mythos 5.2 is restricted to vetted cyber and life-science organisations. Fable 5.2 is the generally available version, with safeguards that block risky areas. Mythos 5.2 is priced from $8 input / $40 output per million tokens [1]. The Fable 5.2 benchmark results are in [1], and Anthropic's docs list a $10/$50 tier that I could not tie to a specific model name [2].
- **Newest cost-effective model: Claude Haiku 5.5, launched 7 Oct 2026.** Anthropic calls it its cheapest, fastest and most capable small model. It costs about 75% less to run than Haiku 4.5 on average [3].
- The docs recommend Opus 5.5 as the default for most workloads. They suggest Fable 5.2 for demanding, long-horizon agentic work [2].

## Price comparison (per million tokens, input / output)
The model-name column is partly stripped in the docs page I fetched [2]. These prices come from the Haiku/Sonnet/Opus comparison in [4], which cites Anthropic's pricing page, and they match the docs page [2].

| Model | Input / Output | Notes |
|---|---|---|
| Haiku 5.5 | $0.10 / $0.50 | Applies to prompts up to 100K tokens. Above that it is $0.50 / $2.50. Batch is half price. [4] |
| Sonnet 5.5 | $2 / $10 | Cache reads were cut to $0.10 on 7 Oct, about 20% cheaper on most agentic work [3][4] |
| Opus 5.5 | $4 / $20 | [4] |
| Fable 5.2 / Mythos 5.2 | Mythos 5.2 from $8 / $40 | Mythos 5.2 fast mode is $16 / $80 [1] |
| Older Opus 4.1 and Opus 4 | $15 / $75 | Much more expensive and older [2] |

## Performance (Anthropic's own benchmarks)
These are vendor-published results, so treat them as a guide for your own testing.

| Benchmark | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| Terminal-Bench 4.0 | 39.2% | 70.6% |
| OSWorld 2.1 (offline subset) | 72.4% | 83.9% |
| FrontierCode 1.1 | 46.4% | 52.1% (xhigh effort) |
| Humanity's Last Exam, no tools | 45.9% | 56.9% |

Source: [3].

Fable 5.2 against Opus 5.5 [1]:

| Benchmark | Fable 5.2 | Opus 5.5 |
|---|---|---|
| FrontierCode 2.0 | 49.1% | 45.5% |
| Humanity's Last Exam, with tools | 74.2% | 67.7% |
| Remote Labor Index | 41.3% | 21.3% |

## Cost-effectiveness takeaways
- **Haiku 5.5 is the best value for high-volume, narrow tasks.** That means summaries, classification, extraction, subagents, computer use and browser use. On OSWorld it reaches about 86% of Sonnet's score at about 5% of the price [3][4]. It is weaker on complex agentic coding, where Anthropic says Sonnet and Opus remain the better choices [3].
- **Haiku 5.5 has a pricing cliff.** Prompts over 100K tokens cost 5× more. Its newer tokenizer also produces about 30% more tokens for the same text than Haiku 4.5 [4].
- **Sonnet 5.5 is the middle option** for most agentic and coding work. It costs half as much as Opus 5.5 and is cheaper still after the cache-read cut [3][4].
- **Opus 5.5 and Fable 5.2 are for the hardest tasks.** Fable 5.2 leads on the benchmarks above, but at the highest prices.

## Caveats
- The benchmarks come from Anthropic's launch posts. The only independent source I opened was a blog [4], which mostly repeats Anthropic's figures. I did not open the Artificial Analysis comparison that appeared in search results.
- The docs table lost its model names, so I could not map every price row to a model with certainty.
- I did not verify Fable 5.2's exact list price or its launch date.


## Sources

1. [Claude Mythos | Anthropic](https://www.anthropic.com/claude/mythos)
2. [Models overview - Claude docs](https://docs.claude.com/en/docs/about-claude/models/overview)
3. [Introducing Claude Haiku 5.5](https://www.anthropic.com/claude-haiku-5-5)
4. [Claude Haiku 5.5 vs Sonnet 5.5 vs Opus 5.5: Real Cost](https://www.alekseialeinikov.com/en/blog/topics/ai/claude-haiku-5-5-vs-sonnet-5-5-vs-opus-5-5)
