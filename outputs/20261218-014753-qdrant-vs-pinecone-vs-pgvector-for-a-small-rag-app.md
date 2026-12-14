# Qdrant vs Pinecone vs pgvector for a small RAG app

## Summary
For a small RAG app, **pgvector** is usually the cheapest and simplest option if you already run Postgres. **Qdrant** is the best fit if you want a dedicated vector DB with a free tier or the option to self-host. **Pinecone** has the least infrastructure to manage, but it has the most pricing tiers and is proprietary. One independent comparison reaches the same conclusion. It says to start with pgvector if you already run Postgres and have a corpus in the low millions of chunks. Move to Qdrant for heavy filtering, native hybrid search or larger scale. Pick Pinecone when "zero infrastructure" is a hard requirement [3].

## Pricing
- **Pinecone**: The plans are Starter (free), Builder ($20/month flat), Standard (minimum $50/month, then pay-as-you-go) and Enterprise (minimum $500/month) [2].
  - Starter is limited to 2 GB storage, 1M read units/month, 2M write units/month and 5 indexes. It runs only on AWS us-east-1 [2].
  - Billing uses four meters: storage, reads, writes and egress [2].
- **Qdrant**: It is open source (Apache 2.0) [3].
  - Qdrant Cloud has a free single-node tier with 0.5 vCPU, 1 GB RAM and 4 GB disk. The free tier has no SLA and no backups [1].
  - The Standard tier is usage-based and adds dedicated resources, HA, backups and a 99.5% SLA [1]. I didn't retrieve exact per-hour rates.
- **pgvector**: The extension is free and open source. Its cost is whatever your Postgres host charges. It gives the lowest incremental cost at small scale, because you often use spare capacity on an instance you already pay for [3]. Managed hosts such as Supabase and Neon offer it [3]. I didn't verify their current prices.

## Hosting
- **pgvector**: It runs on any Postgres, and the major managed services include it: RDS/Aurora, Cloud SQL/AlloyDB, Azure, Supabase and Neon [3].
- **Qdrant**: You can self-host with Docker or Kubernetes. Managed Qdrant Cloud runs on AWS, Azure and GCP. Hybrid and private-cloud options exist [1][3].
- **Pinecone**: It is managed only. Serverless indexes mean you don't size servers [3]. Bring-your-own-cloud is an Enterprise feature [2]. You can't self-host it.

## Ease of use
- **Pinecone**: There is nothing to operate. It offers namespaces, integrated embedding and reranking, and an Assistant product [2][3]. The trade-off is less cost control and vendor lock-in [3].
- **Qdrant**: The Python client is simple and filtering is built into the search. Dense and sparse vectors support native hybrid search. It is a second system, so you must keep it in sync with your main database, including deletes and permission changes [3].
- **pgvector**: It needs only SQL and works with common ORMs. Embeddings sit beside your rows, with transactions and one backup path, so there is no sync problem [3].
  - Filtered search can return fewer results than requested. pgvector 0.8 and later added iterative scans to address this, but test it [3].
  - HNSW indexes work best when they fit in RAM [3].

## Caveats
- The comparison articles are from blogs, and the one I read in full is a single independent source [3]. Pinecone's pricing page is vendor-authored and was truncated, so some plan details were not visible. Pricing changes often, so check the vendor pages and calculators.
- For a small app (under about 1M chunks), all three work. The real choice is whether you want another service to run (Qdrant or Pinecone) or not (pgvector).

## Suggested pick
- You already have Postgres: use pgvector.
- You want a dedicated free store that is easy to start with and can be self-hosted: use Qdrant.
- You want fully managed with no ops: use Pinecone Starter or Builder.

## Sources

1. [Qdrant Pricing](https://qdrant.tech/pricing/)
2. [Pinecone Pricing 2026](https://www.pinecone.io/pricing/)
3. [pgvector vs Qdrant vs Pinecone 2026: Best Vector DB for RAG](https://daydecoder.com/blog/pgvector-vs-qdrant-vs-pinecone-2026-rag-vector-database)
