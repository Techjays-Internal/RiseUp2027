# Qdrant vs Pinecone vs pgvector for a small RAG app

**Summary:** For a small RAG app, all three can start free or nearly free. pgvector is the simplest and cheapest if you already use Postgres. Pinecone needs the least operational work but has a paid floor once you outgrow the free plan. Qdrant sits in between: it's open source, so you can self-host it, and it has a free cloud tier.

## Pricing
- **Qdrant:** The Cloud Free Tier is free forever. It is a single node with 0.5 vCPU, 1 GB RAM and 4 GB disk, and it has no SLA, backups or high availability. The Standard Tier is usage-based and adds dedicated resources, backups, HA and a 99.5% SLA. The open-source version is free to self-host [1]. I didn't find the Standard Tier's per-hour rates on the page I read.
- **Pinecone:** The Starter plan is free. It allows 2 GB storage, 2M write units and 1M read units per month, 5 indexes, and AWS us-east-1 only. Builder is $20/month flat. Standard has a $50/month minimum, then pay-as-you-go. Enterprise has a $500/month minimum [2]. Pinecone's own examples suggest Starter can serve a modest RAG workload, such as a forum bot [2].
- **pgvector:** The extension itself is free. You pay only for the Postgres you run, and there is "no additional service to deploy, monitor, or pay for" [3]. If you already have a database, the extra cost is roughly zero. Managed Postgres providers' prices vary, and I didn't verify them.

## Hosting
- **Qdrant:** You can self-host with Docker or use Qdrant Cloud on AWS, Azure or GCP. Hybrid and private cloud options also exist [1][3].
- **Pinecone:** It is managed only and closed source. BYOC is Enterprise-only. The free Starter plan is limited to AWS us-east-1, and choosing a cloud and region needs Builder or higher [2][3].
- **pgvector:** It works on any Postgres, including RDS, Cloud SQL, Supabase, Neon or your own server [3].

## Ease of use
- **Pinecone:** Per the Encore guide, you get an API key, create an index and query. There are no instances to size and no indexes to tune [3]. Limitations: writes are eventually consistent, and metadata filtering is weaker than SQL [3].
- **Qdrant:** It has a simple client API and rich payload filtering. It is another service to run unless you use the cloud, and your data lives apart from your app database, so you need sync logic [3].
- **pgvector:** It uses plain SQL, so you can join vectors with your app data and keep transactional consistency. The Encore guide suggests it for workloads under about 5M vectors. Tuning and scaling take Postgres expertise, and it scales vertically only [3].

## Recommendation
- If you already run Postgres, use **pgvector**. It is the cheapest and has the fewest moving parts.
- If you want a managed, hands-off service and can accept a possible $20–50/month later, use **Pinecone**.
- If you want a dedicated vector database with open-source portability and a free cloud tier, use **Qdrant**.

**Caveats:** The only neutral comparison I read was the Encore guide. Encore sells Postgres tooling and favors pgvector, so it may be biased. Pricing pages change often. Pinecone's page shows some 2026 promotions. I did not read any benchmarks.

## Sources

1. [Qdrant pricing](https://qdrant.tech/pricing/)
2. [Pinecone pricing](https://www.pinecone.io/pricing/)
3. [Best Vector Databases (2026): pgvector, Pinecone, Qdrant (Encore)](https://encore.dev/articles/best-vector-databases)
