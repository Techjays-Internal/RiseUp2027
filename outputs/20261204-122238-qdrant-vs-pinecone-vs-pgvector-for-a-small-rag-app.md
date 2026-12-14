# Qdrant vs Pinecone vs pgvector for a small RAG app

**Short answer:** If you already run Postgres, use pgvector. It adds no new service and has no extra cost. If you want a dedicated vector database, Qdrant is the more flexible choice and Pinecone is the most hands-off. This is based on the vendors' own pages. I did not benchmark anything and did not read third-party reviews.

| | Pinecone | Qdrant | pgvector |
|---|---|---|---|
| Pricing | Free Starter plan: 2 GB storage, 1M read units/month, 2M write units/month, AWS us-east-1 only, up to 5 indexes. Builder is $20/month flat. Standard has a $50/month minimum, then pay-as-you-go on storage, reads, writes and egress [1]. | Open-source version is free. Cloud has a free forever tier (0.5 vCPU, 1 GB RAM, 4 GB disk, single node). Paid Standard is usage-based on vCPU, RAM, disk, backups and paid inference tokens, billed hourly [2]. | The extension is free and open source. You pay only for the Postgres you run or rent [3]. |
| Hosting | Managed only, on AWS, GCP or Azure on paid plans. Bring-your-own-cloud is Enterprise-only [1]. | Self-host the open-source version, use Qdrant Cloud on AWS, Azure or GCP, or use Hybrid or Private Cloud [2]. | Self-host, or use it on hosted Postgres. The README says it comes preinstalled with many hosted providers and Postgres.app, and can be installed with Docker or a package manager [3]. |
| Ease of use | Easiest to operate because there is no infrastructure. You have to understand its read, write and storage units to predict cost [1]. | Needs an extra service, though the free cloud tier or Docker makes starting easy. You get a dedicated vector API. | You write plain SQL (`ORDER BY embedding <=> ...`) and keep vectors next to your other data, with JOINs, transactions and point-in-time recovery. You tune HNSW or IVFFlat indexes yourself [3]. |

**Caveats**
- Dimension limits in pgvector: `vector` up to 2,000 dimensions, `halfvec` up to 4,000 [3]. Most common embedding models fit within these.
- Pinecone's Starter plan is limited to one region, and its example workloads assume 1024-dimension embeddings [1].
- I did not find a Qdrant paid-tier price in dollars. The pricing page points to a calculator [2].
- The ease-of-use ratings above are my judgment, not measured results.

**Recommendation for a small RAG app**
- You already use Postgres: choose pgvector.
- You want zero operations and are happy with a free or $20/month plan: choose Pinecone.
- You want an open-source option with a free cloud tier and the freedom to self-host later: choose Qdrant.


## Sources

1. [Pinecone Pricing](https://www.pinecone.io/pricing/)
2. [Qdrant Pricing](https://qdrant.tech/pricing/)
3. [pgvector GitHub](https://github.com/pgvector/pgvector)
