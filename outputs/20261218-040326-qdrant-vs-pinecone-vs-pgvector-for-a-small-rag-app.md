# Qdrant vs Pinecone vs pgvector for a small RAG app

## Summary
For a small RAG app, **pgvector** is usually the simplest and cheapest choice if you already run Postgres. **Qdrant** is the best fit if you want a dedicated vector database with a free managed tier and the option to self-host. **Pinecone** is the best fit if you want zero infrastructure, and you pay for that in usage fees and lock-in.

## Pricing
- **Qdrant.** The software is open source, so self-hosting costs only your own infrastructure. Qdrant Cloud has a free-forever tier: one node with 0.5 vCPU, 1 GB RAM and 4 GB disk. It has no HA, backups or SLA. The Standard tier is usage-based and adds dedicated resources, HA, backups and a 99.5% SLA. Premium requires a minimum spend [1]. I did not find specific Standard-tier per-hour rates.
- **Pinecone.** The Starter plan is free but limited to AWS us-east-1, 2 GB storage, 1M read units and 2M write units per month. Builder is $20/month flat. Standard has a $50/month minimum, and you pay as you go above that. Enterprise has a $500/month minimum [2]. Billing is on storage, reads, writes and egress. Pinecone's own examples say the Starter plan covers a roughly 30K-article knowledge base [2].
- **pgvector.** The extension is free and open source [3]. Your only cost is the Postgres you already host. I did not research managed-Postgres prices.

## Hosting
- **pgvector** runs anywhere Postgres runs. It adds a vector type and HNSW/IVFFlat indexes to your existing tables [3].
- **Qdrant** runs as a single binary, in Docker, or as Qdrant Cloud on AWS, Azure or GCP. Hybrid and private-cloud options exist [1][3].
- **Pinecone** is managed only, with no self-hosted version. BYOC is available only on Enterprise [2][3]. It is eventually consistent, so there can be a short delay before upserted records are queryable [3].

## Ease of use
- **pgvector** is the least to operate. Embeddings sit in the same row and transaction as your documents, so there is no second system to keep in sync [3]. Two caveats:
  - HNSW indexes are limited to 2,000 dimensions, or 4,000 with halfvec.
  - Filtered queries need care. HNSW filters after the index scan, so you may need `hnsw.iterative_scan`.
- **Qdrant** has filtering built into the search. In one author's test it gave 0.993 recall on filtered queries at 2.1 ms [3]. You do have to run and learn a separate service.
- **Pinecone** needs no tuning and no index parameters [3]. You do have to learn its units-based billing and its limits.

## Performance
This is one blogger's benchmark on 100K vectors, on a single machine. I did not verify it independently, and the author did not test Pinecone [3].
- pgvector: 0.988 recall at 4.0 ms.
- Qdrant: 0.985 recall at 2.6 ms.
- Both are fast enough at small scale.

## Recommendation
- You already use Postgres and expect up to a few million vectors: choose **pgvector**.
- You want a dedicated vector database, or heavy metadata filtering: choose **Qdrant**. Its free cloud tier is the easiest way to start.
- You want fully managed with no ops, and can accept the $0, $20 or $50+ per month plans: choose **Pinecone**.

## Caveats
- Pricing changes often. Check the vendors' pricing pages.
- The comparison source is a single blog benchmark.

## Sources

1. [Qdrant Pricing](https://qdrant.tech/pricing/)
2. [Pinecone Pricing 2026](https://www.pinecone.io/pricing/)
3. [pgvector vs Pinecone vs Qdrant: Benchmarked for RAG (2026)](https://fabwaseem.com/blog/pgvector-vs-pinecone-vs-qdrant)
