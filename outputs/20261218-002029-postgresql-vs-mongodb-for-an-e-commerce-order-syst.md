# PostgreSQL vs MongoDB for an e-commerce order system

## Summary
For a typical order system, **PostgreSQL is the safer default.** Orders, line items, payments, inventory and customers are relational, and they need strict multi-row consistency. MongoDB can do the job, and it fits well if your data is document-shaped and you model it carefully. This is my judgement from three pages I read: the PostgreSQL and MongoDB docs and one SitePoint article. I did not find or read any independent head-to-head benchmark, and the search tool returned nothing for my first comparison query. Treat performance claims as unverified.

## Key findings

**Transactions and consistency**
- PostgreSQL gives full ACID transactions with four standard isolation levels. Read Committed is the default. Repeatable Read and Serializable are available, and Serializable prevents serialization anomalies [1]. Row-level locking (`SELECT ... FOR UPDATE`) suits tasks like decrementing stock or updating balances [1].
- MongoDB also supports multi-document ACID transactions, including across collections and shards [2].
- MongoDB's own docs say distributed transactions usually cost more than single-document writes. They say transactions should not replace good schema design, and that embedding data often minimizes the need for them [2].
- In MongoDB, a single-document operation is atomic. If an order and its line items are embedded in one document, creating the order is naturally atomic [2].
- Inventory and payments usually span several entities, so they are likely to need transactions in either database.

**Data model**
- Orders have a stable, relational shape: customers, orders, order_items, payments and shipments. Foreign keys and constraints enforce integrity in PostgreSQL. This is the main reason to prefer it. The sources I read don't state this directly.
- Embedding order lines and a snapshot of the shipping address in one document is a natural MongoDB fit. It makes reading a whole order a single fetch [2].
- Product catalogs with varying attributes (a T-shirt has size, while a laptop has CPU and RAM) are where flexible schemas help. PostgreSQL covers this with a hybrid design: typed columns for core fields plus a JSONB column for the rest [3].
- The SitePoint author recommends against filtering or joining often on JSONB keys such as order status. Those should be real columns with B-tree indexes [3].
- JSONB can be indexed with GIN indexes. Updating one key rewrites the whole JSONB value, so it is a poor fit for large, frequently updated nested documents [3].

**Operations and scaling**
- MongoDB is designed for sharding. Its transactions work across shards, with caveats. For example, outside reads at read concern "local" can briefly see one shard's write but not another's after a cross-shard commit [2].
- It also has limits on some operations inside transactions, such as creating collections in cross-shard writes [2].
- Running PostgreSQL alone avoids operating a second database. The SitePoint author, who favors PostgreSQL, says this is hard to overstate [3].

## Suggested choice
| Need | Better fit |
|---|---|
| Strong integrity across orders, inventory and payments; ad-hoc reporting and joins | PostgreSQL |
| Flexible product attributes alongside relational orders | PostgreSQL with JSONB (hybrid) |
| Very high write volume needing horizontal sharding, and read-whole-order access patterns | MongoDB, with embedded order documents |

## Caveats
- The SitePoint article is opinionated and PostgreSQL-leaning, and it is not a neutral comparison. The two vendor docs describe their own products.
- I found no independent benchmark, so I make no claim about which is faster.
- The PostgreSQL page I read is the version 16 docs, and I did not check newer versions.

## Sources

1. [PostgreSQL 16 docs: Transaction Isolation](https://www.postgresql.org/docs/16/transaction-iso.html)
2. [MongoDB Manual: Transactions](https://www.mongodb.com/docs/manual/core/transactions/)
3. [SitePoint: PostgreSQL JSONB Performance Guide](https://www.sitepoint.com/postgresql-jsonb-query-performance-indexing/)
