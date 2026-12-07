# Qdrant vs Pinecone vs pgvector for a small RAG app (Dec 2026)

I compared the three as of December 2026 using vendor pricing pages and docs. For most small RAG apps:

- **pgvector** is the simplest choice if you already use Postgres, or would like to.
- **Pinecone** has the least to set up, and can even turn your text into vectors for you.
- **Qdrant** sits between the two. It's a dedicated vector database you can run free yourself or on its free cloud tier.

All three have a free starting point. The main differences are what happens when the app is idle, how much you'll have to manage yourself, and where your data can live.

## Comparison

| | **Qdrant** | **Pinecone** | **pgvector** |
|---|---|---|---|
| **What it is** | Open-source vector database plus a managed cloud | Managed vector database service only | Open-source add-on to Postgres [3] |
| **Free option** | Run it yourself for free. Cloud free cluster: 0.5 vCPU, 1 GB RAM, 4 GB disk, no card needed [2][5] | Starter plan: up to 2 GB storage, 2M writes and 1M reads a month, 5 indexes, AWS us-east-1 only [1] | The extension itself is free [3]. Hosted free tiers: Supabase gives 500 MB per database [4]; Neon gives 1 GB storage and 100 compute-hours per project [6] |
| **First paid step** | Standard tier, billed hourly for CPU, memory, disk and backups. No fixed price is listed; use their calculator [2] | Builder at $20/month flat. Standard has a $50/month minimum, Enterprise $500 [1] | Supabase Pro from $25/month, which includes 8 GB disk and a small server [4]. Neon Launch is about $0.106 per compute-hour plus $0.35 per GB-month [6] |
| **Hosting** | Your own machine (Docker), Qdrant's cloud on AWS, Azure or GCP, or managed clusters in your own cloud or on your own servers [2][7] | Pinecone's cloud only. Running it in your own cloud account needs the Enterprise plan [1] | Any Postgres you run, plus many hosted providers [3][6] |
| **Ease of use** | One Docker command starts it, with a built-in web dashboard and clients in many languages [7] | Send plain text and Pinecone embeds it for you, with meaning-based and keyword search in one index [8] | Plain SQL: `CREATE EXTENSION vector`, add a vector column, sort by distance. Joins and transactions come with Postgres [3] |
| **Catches** | Unused free clusters are paused after 1 week and deleted after 4 weeks. One node, no automatic backups [5] | You can't host it yourself. The free plan has one region. Billing counts reads, writes, storage and outbound data; small writes cost at least 5 write units, so send records in batches [1] | Supabase free databases pause after 1 week idle [4]. Indexes support at most 2,000 dimensions for standard vectors (4,000 at half precision) [3] |

## Details

**Pricing.** All three are effectively free while you prototype.
- **Pinecone** has the clearest prices: free Starter, $20/month Builder, then a $50/month minimum on Standard [1]. Its own example says the Starter plan can handle about 130,000 chats a day for a small forum bot (database usage only) [1].
- **Qdrant Cloud** bills by the resources your cluster uses [2]. Qdrant says the free cluster holds about 1 million 768-dimension vectors [5], which is plenty for most small RAG apps.
- **pgvector** costs only whatever your Postgres costs. If your app already has a Postgres database, the vectors add nothing extra [3][4][6].

**Hosting and control.**
- **Pinecone** is a hosted service only. Running it in your own cloud account requires Enterprise [1].
- **Qdrant** gives you the most hosting choices, from local Docker up to managed clusters on your own servers [2][7].
- **pgvector** runs wherever Postgres runs [3].

**Ease of use.**
- **Pinecone** has the least plumbing. You send plain text and it creates the vectors, using llama-text-embed-v2 by default. You still split documents into chunks yourself, and you can send at most 96 documents per request [8].
- **pgvector** fits naturally if you know SQL. Your vectors sit next to your app data and can be filtered with normal joins. You choose and tune the search index yourself (HNSW or IVFFlat) [3].
- **Qdrant** has a clean API, filtering on stored fields, and a local dashboard [7]. It is one more service to run, unless you use its cloud.

## My take for a small RAG app
- **Already on Postgres (or using Supabase or Neon)?** Use pgvector. It's one fewer system to run, and it handles the data sizes small apps have.
- **Want the fewest moving parts and no infrastructure?** Use Pinecone Starter, then the $20 Builder plan if you outgrow it. You accept being tied to one vendor.
- **Want a dedicated vector database you can also run yourself?** Use Qdrant: Docker locally, the free cloud cluster for prototypes, a paid cluster for production.

## Caveats
- I didn't find independent speed comparisons for workloads this small, so I've made no claims about speed or search quality.
- Pinecone's pricing table didn't show the Starter price clearly when I read it; it is presented as the free trial-and-small-apps plan [1].
- Qdrant Cloud prices depend on cluster size, so get an exact figure from its calculator [2].
- Most pricing pages said they were updated recently (Pinecone: November 2026) and may change again.

## Sources

1. [Pinecone Pricing](https://www.pinecone.io/pricing/)
2. [Qdrant Cloud Pricing](https://qdrant.tech/pricing/)
3. [pgvector (GitHub)](https://github.com/pgvector/pgvector)
4. [Supabase Pricing](https://supabase.com/pricing)
5. [Qdrant docs – Create a Cluster](https://qdrant.tech/documentation/cloud/create-cluster/)
6. [Neon Pricing](https://neon.com/pricing)
7. [Qdrant Local Quickstart](https://qdrant.tech/documentation/quickstart/)
8. [Pinecone Quickstart](https://docs.pinecone.io/guides/get-started/quickstart)
