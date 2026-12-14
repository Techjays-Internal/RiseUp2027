# Qdrant vs Pinecone vs pgvector for a small RAG app (unverified)

**Status: insufficient verified evidence.** Every page fetch failed with network errors, including the official Qdrant and Pinecone pricing pages and the comparison articles. I read no pages, so I'm not citing any. The points below come from search-result snippets or general background knowledge. Check them before you rely on them.

## Pricing (from search snippets only, not verified)
- **Qdrant:**
  - Snippets say there is a free cloud cluster limited to 1 GB RAM and 4 GB disk, with no high availability.
  - Paid Standard is usage-based and billed hourly. Premium has a minimum spend.
  - The software is open source under Apache 2.0, so self-hosting is free.
- **Pinecone:**
  - Snippets describe a free Starter plan, a $20/mo "Builder" plan, Standard with a $50/mo minimum, and Enterprise from $500/mo.
  - The snippets disagree on which plans exist, so confirm on pinecone.io.
- **pgvector:**
  - It is a free open-source Postgres extension. You pay only for the Postgres you run.
  - If you already have Postgres, the extra cost is near zero. Managed hosts such as Supabase, Neon and RDS support it. This is background knowledge and I didn't check current prices.

## Hosting
- **Pinecone:** managed only (serverless). There is nothing to self-host.
- **Qdrant:** self-host with Docker, or use Qdrant Cloud.
- **pgvector:** runs anywhere Postgres runs, either self-hosted or on a managed host.

## Ease of use (general knowledge, not verified)
- **Pinecone:** the least operational work. You get an API key and an SDK.
- **Qdrant:**
  - It is simple to run in Docker and has a good API, filtering and hybrid search.
  - It adds a second system to operate.
- **pgvector:**
  - It is the easiest if you already use Postgres. You keep your data and vectors together and can use SQL joins and transactions.
  - You have to tune indexes yourself (HNSW or IVFFlat), and it is less specialised at large scale.

## Tentative recommendation for a small RAG app
1. If you already use Postgres and have fewer than a few million vectors, start with pgvector.
2. If you want a dedicated vector store with a free tier or easy self-hosting, use Qdrant.
3. If you want zero operations and accept vendor lock-in and a possible monthly minimum, use Pinecone.

I could not confirm current prices or limits, so check the official pricing pages (qdrant.tech/pricing, pinecone.io/pricing) before deciding.

## Sources

_No reliable sources were found._
