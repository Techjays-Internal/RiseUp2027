# Qdrant vs Pinecone vs pgvector for a small RAG app

**Summary:** For a small RAG app, pgvector is the simplest and cheapest choice if you already run Postgres. Qdrant fits if you want a dedicated vector database that you can self-host or use on a free cloud tier. Pinecone is the least work to operate, but it is cloud-only and its paid tiers have a minimum fee. This is a short comparison based on three sources. One is a single-author benchmark blog, so treat the benchmark numbers as indicative.

## Pricing
| | Pricing |
|---|---|
| **pgvector** | The extension is free and open source. You pay only for the Postgres you run, or nothing extra if you already have it [3]. I did not check managed-Postgres prices. |
| **Qdrant** | The open-source version is free to self-host. Qdrant Cloud has a free-forever single-node cluster (0.5 vCPU, 1 GB RAM, 4 GB disk, no high availability). The Standard tier is usage-based and billed hourly for vCPU, RAM and disk, with no flat list price [2]. |
| **Pinecone** | Starter is free, with 2 GB storage, 2M writes/month and 1M reads/month, on AWS us-east-1 only. Builder is $20/month flat. Standard has a $50/month minimum and Enterprise has a $500/month minimum [1]. |

I did not verify Qdrant's own calculator figure of about $34/month for 1M 1536-dimension vectors. It appeared only in a search snippet from a third-party page.

## Hosting
- **pgvector:** It runs anywhere Postgres runs [3].
- **Qdrant:** You can self-host with a single binary or Docker, or use Qdrant Cloud on AWS, Azure or GCP. Hybrid and private cloud options also exist [2][3].
- **Pinecone:** It is managed and serverless, with no self-hosted version. Bring-your-own-cloud is available only on the Enterprise tier [1][3].

## Ease of use
- **pgvector:**
  - It needs only `CREATE EXTENSION` and a vector column, and you query it with SQL.
  - Embeddings sit in the same row and transaction as your documents, so there is no second system to keep in sync.
  - HNSW indexing is limited to 2,000 dimensions (4,000 for halfvec), so a 3,072-dimension model needs halfvec or shortened embeddings.
  - In one benchmark on 100k vectors, it reached about 0.98 recall at 2.6–4 ms [3].
- **Qdrant:**
  - It is a purpose-built engine with payload filtering built into the index search.
  - In the same benchmark it was about 1.5× faster than pgvector at equal recall, and built its index faster (30.8 s vs 69.1 s) [3].
  - It is one more service to run if you self-host.
- **Pinecone:**
  - It needs no infrastructure work.
  - It can also embed and rerank for you, and the Starter plan allows up to 5 indexes [1].
  - Its consistency is eventual, not transactional [3].
  - The benchmark author did not test Pinecone, so there are no performance numbers for it [3].

## Recommendation
- If you already use Postgres and have up to a few million vectors, use pgvector [3].
- If you want a dedicated vector database, or expect heavy filtering, start on Qdrant's free tier or self-host it.
- If nobody on your team wants to operate a database, use Pinecone Starter. Plan for the $20–$50/month floor once you outgrow it.

**Caveats:** Pricing comes from vendor pages dated November 2026 and may change. The benchmark ran on one machine with 100k vectors, so it says little about larger scale.

## Sources

1. [Pinecone Pricing 2026](https://www.pinecone.io/pricing/)
2. [Qdrant Cloud Pricing](https://qdrant.tech/pricing/)
3. [pgvector vs Pinecone vs Qdrant: Benchmarked for RAG in 2026](https://dev.to/fabwaseem/pgvector-vs-pinecone-vs-qdrant-benchmarked-for-rag-in-2026-56e4)
