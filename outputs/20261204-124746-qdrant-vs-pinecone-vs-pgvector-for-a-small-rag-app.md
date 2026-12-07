# Qdrant vs Pinecone vs pgvector for a small RAG app

**Summary:** For a small RAG app, start with pgvector if you already use Postgres. Use Qdrant if you want a dedicated vector engine that you can self-host or run as a cloud cluster. Use Pinecone if you want zero database operations. All three are good enough for small RAG. The differences are in who runs the database and how the bill grows. I did not run my own benchmarks. The comparison article I used [3] also did not benchmark. It worked from list prices and docs.

| | pgvector | Qdrant | Pinecone |
|---|---|---|---|
| What it is | Postgres extension | Open-source engine (Apache 2.0) plus managed cloud [3] | Fully managed, closed-source service [3] |
| Free tier | Extension is free. Supabase Free is 500 MB and pauses after a week idle [3] | Free-forever single-node cluster: 0.5 vCPU, 1 GB RAM, 4 GB disk, with no high availability [2] | Starter: 2 GB storage, 2M writes and 1M reads a month, AWS us-east-1 only [1] |
| Paid entry | Supabase Pro from $25/mo. Compute runs from $10 (1 GB) upward [3] | Standard is usage-based, billed hourly for vCPU, memory, disk and backups. There is no flat rate on the page, only a calculator [2] | Builder is $20/mo flat. Standard has a $50/mo minimum, then about $0.33/GB storage and $16–18 per million reads [1][3] |
| Hosting | Anywhere Postgres runs | Self-host (OSS), managed cloud on AWS, Azure or GCP, Hybrid Cloud, or Private Cloud [2] | Pinecone only. BYOC is Enterprise-only (from $500/mo) [1] |
| Ease of use | Easiest if you already use Postgres. Vectors and data share one database, one backup and one transaction [3] | Needs a second system that you keep in sync. Filtered fields need payload indexes [3] | Nothing to size or tune. Create an index and send vectors. It is eventually consistent, so new upserts may not be searchable immediately [3] |

**Pricing notes**
- Pinecone's Starter plan is aimed at small apps. Its own example is a forum RAG bot with about 130K chats a day [1]. The $50 Standard minimum can be more than a small app needs [1].
- At 1M vectors with 1,536 dimensions, memory drives the cost. pgvector needs a large instance (32 GB RAM), while Qdrant needs about 7 GB unquantized, or about 1 GB with quantization [3]. Pinecone is cheapest at low query volume, and its cost scales with queries [3]. A small app with tens of thousands of vectors would be far below these figures.
- Qdrant's free tier is the most generous for a self-contained prototype. Its upgrade path is a dedicated cluster [2].

**Caveats**
- The comparison source [3] is a single independent blog and not a rigorous benchmark. Its figures date from October 2026.
- Pinecone's plans changed recently, with a new Builder tier. Check the current pricing page before you commit.
- I did not find a Qdrant Cloud price for a specific cluster size. Use their calculator.


## Sources

1. [Pinecone Pricing](https://www.pinecone.io/pricing/)
2. [Qdrant Cloud Pricing](https://qdrant.tech/pricing/)
3. [pgvector vs Qdrant vs Pinecone: Which Vector DB for RAG?](https://iimagined.ai/blog/pgvector-vs-qdrant-vs-pinecone)
