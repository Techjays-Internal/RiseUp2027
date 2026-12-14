# Qdrant vs Pinecone vs pgvector for a small RAG app

**Summary:** For a small RAG app, pgvector is usually the simplest and cheapest choice if you already use Postgres. Qdrant fits when vector search is the main workload, and it has a free cloud tier and a self-host option. Pinecone needs the least operations work, but it is cloud-only and its paid plans have monthly minimums.

| | pgvector | Qdrant | Pinecone |
|---|---|---|---|
| What it is | Postgres extension | Open-source vector engine (Rust) | Managed serverless service |
| Pricing | The extension is free. You pay only for your Postgres hosting (not researched here). | Free forever tier (0.5 vCPU, 1 GB RAM, 4 GB disk). Standard is usage-based. Premium has a minimum spend [2]. | Starter is free, with limits of 2 GB storage, 2M write units and 1M read units per month, in AWS us-east-1 only. Builder is $20/month flat. Standard has a $50/month minimum. Enterprise has a $500/month minimum [3]. |
| Hosting | Any Postgres, self-hosted or managed. | Self-host (OSS, single binary or Docker) or Qdrant Cloud on AWS, Azure or GCP. Hybrid and private cloud options exist [1][2]. | Managed only, with no self-hosted version [1]. A bring-your-own-cloud option exists on Enterprise [3]. |
| Ease of use | You use SQL, and embeddings sit in the same row and transaction as your documents. Filtering needs care (see below) [1]. | Official clients, with filters built into the search. The free cloud tier includes cloud inference on selected Qdrant-hosted models [1][2]. | You never tune index parameters. Writes are eventually consistent, and there are operation limits [1]. Integrated embedding and reranking are available [3]. |

**Performance** (one benchmark, from a single blogger; it did not test Pinecone) [1]:
- The test used 100k OpenAI embeddings of 1,536 dimensions.
- pgvector reached about 0.99 recall at about 4 ms. Qdrant reached about 0.985 recall at 2.6 ms.
- Both are fast enough at this scale.
- With filters, Qdrant gave 0.993 recall at 2.1 ms. pgvector's results depended on the query plan Postgres chose. You may need `hnsw.iterative_scan` (available since pgvector 0.8.0).
- pgvector's HNSW index supports up to 2,000 dimensions, or 4,000 with `halfvec`.

**Recommendation:**
- If you already run Postgres and expect up to a few million vectors, use pgvector. It avoids keeping a second system in sync [1].
- If you want a separate vector store at no cost, use Qdrant's free tier or self-host it.
- If nobody on your team wants to run infrastructure, use Pinecone Starter. Plan for at least $20–50/month once you outgrow it.

**Caveats:**
- I did not verify actual pgvector hosting prices, such as Supabase or RDS.
- Qdrant's Standard per-hour rates were not visible on the page I read.
- The Pinecone pricing page had a truncated plan table, and its example workloads are illustrative.
- The benchmark is a single third-party blog post.
- Two of my initial searches returned nothing, and I did not read the other comparison articles that came up.

## Sources

1. [pgvector vs Pinecone vs Qdrant: Benchmarked for RAG (2026)](https://fabwaseem.com/blog/pgvector-vs-pinecone-vs-qdrant)
2. [Qdrant Pricing](https://qdrant.tech/pricing/)
3. [Pinecone Pricing](https://www.pinecone.io/pricing/)
