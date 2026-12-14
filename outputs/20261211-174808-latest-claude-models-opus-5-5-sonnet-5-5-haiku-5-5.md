# Latest Claude models: Opus 5.5, Sonnet 5.5, Haiku 5.5 (cost and performance)

## Summary
As of today (2026-12-11), the newest Claude family I could find is **Claude 5.5**: Opus 5.5 (Sep 22, 2026), Sonnet 5.5 (~Sep 28) and **Haiku 5.5 (Oct 7, 2026)**. Anthropic's docs also list a pricier tier above Opus, called Fable 5.2 (and Mythos 5.x). I found no release newer than Haiku 5.5 in the Claude 5.5 line, but I did not check for anything after October. Yes, there are cost-effective launches: Haiku 5.5 is the cheapest, and Sonnet 5.5 and Opus 5.5 both cost less than their predecessors.

## Current pricing (per million tokens, input / output)
| Model | Price | Notes |
|---|---|---|
| Fable 5.2 | $8 / $40 | Top tier [2] |
| Opus 5.5 | $4 / $20 | 20% cheaper than Opus 5 ($5/$25). Cache reads $0.20. Batch $2/$10 [2][3] |
| Sonnet 5.5 | $2 / $10 | Same price as Sonnet 5. Cache reads halved to $0.10 [1][2] |
| Haiku 5.5 | $0.10 / $0.50 for prompts up to 100K tokens, $0.50 / $2.50 above that | Batch API gives 50% off [2] |
| Haiku 4.5 (legacy) | $1 / $5 | [4] |

All models in this list have a 1M-token context window [2]. Batch processing takes 50% off, and prompt caching cuts repeated input costs further [2][3].

## Cost-effectiveness launches
- **Haiku 5.5:** Anthropic calls it its cheapest, fastest and most capable small model. It costs about 75% less than Haiku 4.5 on average [1]. It is meant for summaries, classification, extraction, compaction and subagents, and for speed-sensitive work such as customer support and browser use [1].
- **Sonnet 5.5:** Anthropic says it is 30%+ faster than Sonnet 5 and costs up to 30% less per task at the same sticker price, because it uses fewer tokens. The cache-read cut then lowers agentic costs by around another 20% [1][5].
- **Opus 5.5:** Anthropic says typical workloads run about 40% cheaper because of the lower price plus fewer tokens used (reported by CloudZero) [3].

## Performance comparison (Anthropic's own benchmarks, so vendor-reported)
| Benchmark | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---|---|---|
| Terminal-Bench 4.0 (agentic coding) | 39.2% | 70.6% | 66.4% |
| GDPval-AA (knowledge work) | 1620 | 1844 | 1846 |
| OSWorld 2.1 (computer use) | 72.4% (offline subset) | 80.1% (partial) | 81.8% (partial) |
| Humanity's Last Exam (with tools) | 57.4% | 64.5% | 67.7% |
| CursorBench 4.0 | n/a | 55.5% | 57.8% |
| FrontierCode 1.1 | 46.4% | 46.2% at Max effort (52.1% at Xhigh) | 54.4% |

Sources for the table: [1][5]. The benchmark versions differ in places (for example OSWorld subsets and effort settings), so treat close scores as roughly equal.

Takeaways:
- **Sonnet 5.5 is the best value for most work.** It scores nearly level with Opus 5.5 on knowledge work and within about two points on CursorBench, at half the price of Opus 5.5 [5]. Anthropic still says Opus 5.5 is clearly stronger on complex, open-ended work needing sustained judgment [5].
- **Opus 5.5** suits hard tasks where failure is expensive. It is now cheaper than earlier Opus models.
- **Haiku 5.5** is far cheaper but weaker on complex agentic coding (39% vs 71% on Terminal-Bench). Anthropic itself says to use Sonnet or Opus for complex agentic coding and Haiku for narrowly scoped, high-volume tasks [1].
- **A common pattern is routing:** Haiku for simple steps, Sonnet by default, Opus for the hardest tasks.

## Caveats
- Benchmarks come from Anthropic's launch pages. I did not find an independent benchmark in my sources.
- Models from Claude 4.7 onward use a newer tokenizer that counts about 30% more tokens for the same text. Compare cost per task, not just per-token price [2][3].
- Anthropic's pricing page rendered with several model names missing, so I took the Opus 5.5, Sonnet 5.5 and Haiku 5.5 prices from the model docs, the Anthropic announcements and CloudZero. Those sources agree.
- A June 2026 blog post [4] is out of date. It lists Sonnet 5 and Opus 4.8 as current.

## Sources

1. [Introducing Claude Haiku 5.5 (Anthropic)](https://www.anthropic.com/claude-haiku-5-5)
2. [Claude Haiku 5.5 - Claude Platform Docs](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
3. [Claude Opus pricing in 2026 (CloudZero)](https://www.cloudzero.com/blog/claude-opus-pricing/)
4. [Claude API Token Pricing 2026 (lucaberton.com, June 2026, outdated)](https://lucaberton.com/blog/claude-api-pricing-2026-fable-opus-sonnet-haiku/)
5. [Introducing Claude Sonnet 5.5 (Anthropic)](https://www.anthropic.com/claude-sonnet-5-5)
