# Qdrant vs Pinecone vs pgvector for a small RAG app

**Summary:** For a small RAG app (roughly under a few million vectors), all three can be run for $0 while prototyping. pgvector is usually the cheapest and simplest if you already use Postgres. Qdrant gives the best dedicated vector features, with the option to self-host. Pinecone is the least work to operate but has the least flexible pricing once you leave the free tier.

## Pricing
| | Free option | Paid |
|---|---|---|
| **Pinecone** | Starter: 2 GB storage, 2M writes/mo, 1M reads/mo, 5 indexes, AWS us-east-1 only [1] | Builder $20/mo flat; Standard $50/mo minimum, then pay-as-you-go; Enterprise $500/mo minimum [1] |
| **Qdrant** | Free forever cluster: 0.5 vCPU, 1 GB RAM, 4 GB disk, no HA [2]. The open-source engine is free to self-host [3] | Standard is usage-based and billed hourly. There is no public price list, only a calculator [2][3]. One review's calculator run gave about $34–$103/mo for 1M 1536-dim vectors, depending on quantization [3] |
| **pgvector** | The extension is free. Managed Postgres hosts have free tiers, e.g. Neon Free gives 1 GB per project and Supabase Free 500 MB, though Supabase pauses idle projects after a week [4] | You pay your Postgres host's normal price. No separate vector-DB bill (I did not verify specific paid Postgres prices) |

## Hosting
- **Pinecone:** managed only, proprietary. Bring-your-own-cloud is available only on Enterprise [1]. The free tier is limited to one region and cloud [1].
- **Qdrant:** open source (Apache 2.0). You can self-host or use Qdrant Cloud on AWS, Azure or GCP. Hybrid and Private Cloud options exist [2].
- **pgvector:** a Postgres extension. It runs anywhere Postgres runs, including managed services such as Neon and Supabase [4]. It also lives in the same database as your app data.

## Ease of use (partly judgement; not rigorously tested)
- **Pinecone:** no servers to run, and the free-tier examples include a RAG use case [1]. The trade-off is vendor lock-in and a usage meter on reads, writes and storage [1].
- **Qdrant:** a simple managed free cluster gets you started quickly. Cost planning needs the calculator, and RAM drives the price [3].
- **pgvector:** easiest if you already have Postgres, because you can join vectors with relational data in SQL. Third-party comparison articles I found in search results (not read in full) generally suggest pgvector for datasets under about 5M vectors, and Qdrant or Pinecone for larger or filter-heavy workloads. Treat those claims as unverified.

## Recommendation
- Already on Postgres, or want one system: **pgvector**.
- Want a dedicated engine with a no-card free tier and an escape hatch to self-hosting: **Qdrant**.
- Want zero ops and are fine with $20–50/mo or more later: **Pinecone**.

## Caveats
- Qdrant's cloud rates are not published, and the cost figures come from one third-party run of the calculator [3].
- Plan details change often. Pinecone's Builder plan is new, and the Neon and Supabase limits were checked in October 2026 [4].
- I did not find or read independent benchmarks, so performance claims are not covered here.

## Sources

1. [Pinecone Pricing 2026](https://www.pinecone.io/pricing/)
2. [Qdrant Cloud Pricing](https://qdrant.tech/pricing/)
3. [Qdrant Pricing (November 2026) – Markaicode](https://markaicode.com/pricing/qdrant-pricing/)
4. [Neon vs Supabase Free Tier](https://neon.com/guides/neon-vs-supabase-free-plan)
