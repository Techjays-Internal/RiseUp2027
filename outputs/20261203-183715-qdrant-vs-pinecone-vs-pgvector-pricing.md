# Qdrant vs Pinecone vs pgvector pricing

**Summary:** The three are priced on different models. Pinecone charges for usage plus a plan minimum. Qdrant Cloud charges for the cluster resources you provision. pgvector is a free extension, so you pay only for the Postgres host. I could not retrieve per-unit rates for Pinecone or Qdrant, so this is a structural comparison and not a cost-per-workload one.

**Pinecone** (serverless, usage-based) [1]
- Starter is free. It is limited to AWS us-east-1, 2 GB storage, 1M read units/month, 2M write units/month and 1 GB egress.
- Builder is $20/month flat.
- Standard has a $50/month minimum, then pay-as-you-go. It includes a 3-week trial with $300 in credits.
- Enterprise has a $500/month minimum. It adds a 99.95% SLA (with annual commitment), BYOC, private endpoints and HIPAA compliance.
- There are four billing meters: storage (GB), reads, writes and egress.
  - A query costs 1 read unit per GB of the namespace searched, with a minimum of 0.25.
  - An upsert costs 1 write unit per KB, with a minimum of 5 per request.
  - Dedicated Read Nodes are billed at a fixed hourly rate instead.
- The page I retrieved was truncated, so I did not get the exact per-unit dollar rates. Pinecone's pricing calculator has them.

**Qdrant** [2]
- The open-source version is free to self-host. You pay only for your own infrastructure.
- Qdrant Cloud has a free tier. It is a single node with 0.5 vCPU, 1 GB RAM and 4 GB disk, free forever.
- The Standard tier is usage-based. It bills hourly for vCPU, RAM, storage, backup storage and paid inference tokens, on dedicated clusters. The SLA is 99.5% for a single zone, 99.9% for a single AZ and 99.95% for multi-AZ.
- Premium requires a minimum spend and is quoted on request. It adds SSO and private VPC links.
- Hybrid Cloud and Private Cloud are custom-priced.
- The page gives no dollar rates. Qdrant has a pricing calculator.

**pgvector**
- It is an open-source Postgres extension with no license cost. I did not fetch a primary source for this. Search snippets from comparison sites say the same, and say you pay only for the database host (self-hosted, or managed hosts such as Supabase, Neon or Railway).
- One third-party snippet lists Supabase at Free, Pro $25/month and Team $599/month. I did not verify this against Supabase's own page, so check it before relying on it.
- In practice, cost depends on instance size (RAM matters for vector indexes) and storage. Adding pgvector to a Postgres database you already run adds little or nothing.

**Takeaways**
- For small or prototype use, all three are free or nearly free. Pinecone Starter is capped. Qdrant's free cluster is 1 GB RAM. pgvector can sit on an existing database.
- Pinecone's costs scale with query and write volume, and you pay at least $50/month in production. Qdrant's costs scale with the cluster size you provision. That is more predictable but means paying for idle capacity.
- pgvector is usually cheapest if you already run Postgres. At very large scale you may need bigger instances, and you do the operational work yourself.

**Caveats:** Prices change often (the Pinecone page was updated in November 2026). The per-unit rates and the pgvector host costs were not verified from primary sources. Use the vendors' calculators with your own vector count, dimensions and query rate.

## Sources

1. [Pinecone Pricing](https://www.pinecone.io/pricing/)
2. [Qdrant Pricing](https://qdrant.tech/pricing/)
