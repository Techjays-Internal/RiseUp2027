# Qdrant vs Pinecone vs pgvector for a small RAG app

## Summary

For a small RAG app, the choice mostly depends on whether you already run Postgres:

- **pgvector** is the cheapest option if you already have a Postgres database. The extension is free, and managed hosts such as Neon and Supabase make it available. Its main limits are that you tune retrieval yourself and that HNSW indexes cap `vector` columns at 2,000 dimensions (4,000 for `halfvec`) [3][4].
- **Pinecone** is the easiest fully managed option. Its free Starter tier is generous for a prototype or small app, but on that tier it is limited to AWS us-east-1 [1].
- **Qdrant** has a free managed tier with tight limits (1 GB RAM, 4 GB disk, no high availability), and it is simple to run locally with Docker [2][5]. Its paid Standard pricing is not published on the official page, so you need to check the console or get a quote.

## Pricing

**Pinecone** (official pricing page, Dec 2026) [1]:
- Starter: free. Up to 2 GB storage, 2M write units/mo, 1M read units/mo, 1 GB egress/mo, up to 5 indexes, AWS us-east-1 only, community support.
- Builder: $20/month flat, with higher limits, multiple projects and users, and a choice of cloud and region.
- Standard: $50/month minimum, then pay-as-you-go. Enterprise: $500/month minimum.
- Serverless usage is metered on storage, reads, writes and egress. A query costs 1 read unit per GB of the namespace searched (minimum 0.25), and the number of results returned does not change the cost. So the bill depends on index size and query volume [6].

**Qdrant** (official pricing page) [2]:
- Free Tier: "free forever" for testing and prototypes. One node with 0.5 vCPU, 1 GB RAM and 4 GB disk. No high availability or backups.
- Standard Tier: usage-based, with dedicated resources, backups, a 99.5% SLA and 10x5 support. The page does not list per-GB or per-month rates.
- Premium and Enterprise: minimum spend or custom pricing.
- The open-source Qdrant server is licensed under Apache 2.0, so self-hosting has no license fee. The main cost is your own server [5].

**pgvector** (open-source Postgres extension) [3]:
- The extension itself costs nothing. Your cost is the Postgres host.
- Neon: pgvector is available on every Neon plan with no add-on required [4].
- Supabase: the Free plan includes a 500 MB database, but free projects pause after a week of low activity. Pro is $25/month per database-only project, which includes $10/month of compute credits, 8 GB disk, daily backups kept 7 days, and no pausing [7].

## Hosting

- **Pinecone:** fully managed, serverless, cloud-only. Bring-your-own-cloud (BYOC) is an Enterprise option [1].
- **Qdrant:** Qdrant Cloud on AWS, Azure or GCP (free and Standard tiers), plus Hybrid Cloud and Private Cloud options for enterprise customers [2]. It can also be run locally or self-hosted with Docker [5].
- **pgvector:** runs wherever Postgres runs, including your own server and managed hosts such as Neon and Supabase. You enable it with `CREATE EXTENSION vector;` in each database where you want it [3][4].

## Ease of use

- **Pinecone:** the least operational work. Serverless means there is no cluster to size. The metered pricing model takes some effort to predict, because reads, writes, storage and egress are billed separately [6].
- **Qdrant:** one `docker run` command starts a local server with a web dashboard. Official clients exist for Python, JavaScript, Rust, Java, C# and Go [5]. Managed Cloud offers API, Terraform, Pulumi and CLI automation on paid tiers [2]. Self-hosting means you handle backups and upgrades yourself.
- **pgvector:** if you know SQL, the learning curve is small. You store embeddings in a `vector(n)` column and query with `ORDER BY embedding <=> '[...]' LIMIT k`. Metadata filters, joins and transactions come from Postgres for free. Approximate search needs an HNSW index, and tuning `m`, `ef_construction` and `ef_search` is up to you [3].

## Practical recommendation

- **Already on Postgres, or want one database:** pgvector on Neon or Supabase. Keep embeddings next to your app data. Check the 2,000-dimension HNSW limit if your embedding model is larger.
- **Want zero infrastructure:** Pinecone Starter for a prototype, then Builder or Standard. Estimate read-unit costs against your expected query volume and index size.
- **Want an open-source option you can move between hosts:** Qdrant. Use the free Cloud tier or a local Docker instance for development, and get a Standard quote before production.

## Caveats and gaps

- Pricing changes. The Pinecone figures come from its pricing page, which also mentions promotions through Dec 31, 2026 that double included embedding tokens. Verify current numbers before deciding.
- I could not find Qdrant's paid per-unit rates on its official site. A third-party guide lists per-GB-hour rates, but I could not verify them against Qdrant's site, so I did not use them.
- I did not find a neutral, independent head-to-head benchmark. Several searches failed with network errors, and I ran out of page-fetch budget before I could read additional sources. Retrieval quality and latency at your data size are therefore not covered. Test with your own data before choosing.
- I did not read Qdrant's installation page or any independent comparison article in full. Claims about self-hosting beyond Docker are not covered here.

## Sources

1. [Pinecone Pricing 2026: Plans, Usage Rates, and Billing](https://www.pinecone.io/pricing/)
2. [Pricing for Cloud and Vector Search Solutions | Qdrant](https://qdrant.tech/pricing/)
3. [pgvector GitHub README](https://github.com/pgvector/pgvector)
4. [The pgvector extension - Neon Docs](https://neon.com/docs/extensions/pgvector)
5. [Local Quickstart - Qdrant](https://qdrant.tech/documentation/quickstart/)
6. [Understand Pinecone cost - Pinecone Docs](https://docs.pinecone.io/guides/cost/understand-cost)
7. [How much does a database-only Supabase project cost? - Supabase](https://supabase.com/kb/faqs/platform/database-only-cost)
