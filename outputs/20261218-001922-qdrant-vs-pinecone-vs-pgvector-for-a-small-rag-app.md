# Qdrant vs Pinecone vs pgvector for a small RAG app

## Summary
For a small RAG app (under about 1M vectors), the cheapest and simplest choice is **pgvector** if you already run Postgres. If you want a managed service with no ops, **Pinecone** is the easiest to start with. **Qdrant** is a good middle option. It has a free managed cluster and a portable open-source engine, but it needs more sizing and ops work if you self-host. One independent guide says to use pgvector if you run Postgres and have fewer than a few million vectors [3]. That guide is a single opinionated source, so treat it as a rule of thumb.

## Comparison

| | pgvector | Qdrant | Pinecone |
|---|---|---|---|
| Pricing | The extension is free. You pay for your Postgres hosting [1][3]. | Free managed tier forever: 0.5 vCPU, 1 GB RAM, 4 GB disk. The Standard tier is usage-based, billed on CPU, memory and disk [2]. | Starter is free (up to 2 GB storage, 2M write units and 1M read units per month, AWS us-east-1 only). Builder is $20/month flat. Standard has a $50/month minimum. Enterprise has a $500/month minimum [4]. |
| Hosting | Runs inside Postgres. It's preinstalled on many hosted providers and installs via Docker, apt and others [1]. | Open source, so you can self-host. Managed cloud runs on AWS, Azure and GCP. Hybrid and private cloud options exist [2][3]. | Managed only. There is no self-hosted option, though the Enterprise plan offers bring-your-own-cloud [3][4]. |
| Ease of use | Queries are plain SQL, such as `ORDER BY embedding <=> ...`, with HNSW and IVFFlat indexes. Vectors can be updated in the same transaction as your other data [1][3]. | Its own API and client libraries. The free cloud tier includes cloud inference on selected models. If self-hosted, you handle RAM sizing, snapshots and upgrades [2][3]. | Serverless with no index tuning or capacity planning. Integrated embedding and reranking are available [3][4]. |

## Caveats
- **Free-tier limits.** Pinecone's Starter plan is limited to one cloud region and a small quota [4]. Qdrant's free cluster has no SLA, no backups and no scaling [2].
- **Pinecone costs.** Usage-based pricing is cheap at low, spiky traffic and gets expensive at sustained high throughput. Qdrant's cluster pricing is the reverse [3].
- **Pricing changes often.** I read the pricing pages directly. I haven't verified Qdrant's per-GB paid rates, so check the Qdrant calculator for those.
- **Independent evidence is thin.** The only neutral source I read is the learnbackend.com guide [3]. It gives rule-of-thumb scale thresholds rather than benchmarks:
  - pgvector is fine up to about 1M vectors.
  - It remains workable up to about 10M, with tuning.
  - Specialist engines pay off beyond that, or when you need hard latency targets.
- **Separate vector stores need syncing.** With Qdrant or Pinecone you must keep your documents and their embeddings in sync yourself. pgvector avoids this [3].
- **Lock-in.** Pinecone has high lock-in. Qdrant has low lock-in because you can move to self-hosting [3].

## Recommendation
- **You already have Postgres:** use pgvector.
- **You have no database yet and want zero ops:** use Pinecone Starter or Builder.
- **You want open source with a managed option:** use Qdrant. Start on the free tier and keep the option of self-hosting.

## Sources

1. [pgvector GitHub README](https://github.com/pgvector/pgvector)
2. [Qdrant Pricing](https://qdrant.tech/pricing/)
3. [pgvector vs Pinecone vs Qdrant: Which to Use (2026) – learnbackend.com](https://learnbackend.com/guides/pgvector-vs-pinecone-vs-qdrant/)
4. [Pinecone Pricing](https://www.pinecone.io/pricing/)
