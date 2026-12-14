# Qdrant vs Pinecone vs pgvector for a small RAG app

**Summary:** For a small RAG app, pgvector is the cheapest and simplest option if you already run Postgres. Qdrant is the best dedicated vector DB if you want a free self-hosting path or a free cloud tier. Pinecone is the least work to operate but is closed-source and managed-only.

Scope note: I read only the vendor pages, so the ease-of-use points below are my own judgement, not benchmarked or independently sourced. I did not find current Qdrant Standard-tier rates, since pricing is usage-based and set by a calculator. I also did not fetch managed-Postgres prices.

| | Qdrant | Pinecone | pgvector |
|---|---|---|---|
| Pricing | Open-source (OSS) is free to self-host. The cloud free tier is a single node with 0.5 vCPU, 1 GB RAM and 4 GB disk, free forever. The Standard tier is billed hourly on vCPU, RAM, disk, backups and paid inference tokens [1]. | The Starter plan is free, in AWS us-east-1 only, with up to 2 GB storage, 2M write units and 1M read units per month, and 5 indexes. Builder is $20/month flat. Standard has a $50/month minimum, and Enterprise has a $500/month minimum [2]. | The extension is free and open-source [3]. You pay only for the Postgres host. |
| Hosting | Self-host OSS, Qdrant Cloud on AWS, Azure or GCP, Hybrid Cloud on your own infrastructure, or Private Cloud [1]. | Managed only. Builder and above can choose cloud and region. Bring-your-own-cloud is Enterprise only [2]. | Runs anywhere Postgres does. It installs via Docker, apt and others, and is preinstalled on many hosted providers [3]. |
| Ease of use | Purpose-built vector API with a free cloud inference option [1]. | Fully managed with no servers to run. It offers integrated embedding and reranking, and its Starter plan lists a forum RAG bot example [2]. | Plain SQL. Vectors sit alongside your relational data with joins, ACID transactions and point-in-time recovery [3]. |

**Caveats:**
- **Qdrant free tier:** the free cluster has no high availability and is meant for prototypes [1].
- **Pinecone cost model:** it bills on storage, reads, writes and egress, so costs depend on usage [2]. The Starter plan's limits may be enough for a small app, but it is region-locked.
- **pgvector limits:** the `vector` type supports up to 2,000 dimensions, or 4,000 with `halfvec` [3]. Index tuning (HNSW or IVFFlat) is your responsibility, and so is the Postgres hosting.

**Recommendation:**
- If you already use Postgres, or want a single datastore, choose pgvector.
- If you want a dedicated vector DB with an exit path to self-hosting, choose Qdrant.
- If you want zero operations and accept vendor lock-in, choose Pinecone, starting on its free plan.


## Sources

1. [Qdrant pricing](https://qdrant.tech/pricing/)
2. [Pinecone pricing](https://www.pinecone.io/pricing/)
3. [pgvector GitHub](https://github.com/pgvector/pgvector)
