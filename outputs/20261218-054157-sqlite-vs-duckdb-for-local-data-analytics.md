# SQLite vs DuckDB for local data analytics

## Summary
For local analytics (aggregations, joins and scans over many rows), **DuckDB is generally the better fit**. **SQLite is better for application storage**: transactional workloads, point lookups, and maximum portability. Both are embedded, serverless, and store data in a single file, and many teams use both [1][2][3].

## Key differences
- **Storage and execution.** SQLite is row-oriented with B-tree indexes and processes rows one at a time. DuckDB is columnar with a vectorized engine that processes batches of values. DuckDB's own docs say this "greatly reduces overhead" compared with SQLite, PostgreSQL and MySQL on OLAP queries [1][2][3].
- **Speed.**
  - A vendor blog (Fastero, which sells a DuckDB-based product) claims 10–100x faster analytical queries on DuckDB. It also reports SQLite taking over 3 minutes against DuckDB's under 2 seconds at 100M rows [3].
  - Treat those figures as indicative, not independent benchmarks. They are anecdotal and come from a vendor.
  - Point lookups such as `WHERE id=42` favor SQLite [2][3].
- **Data files.** DuckDB can query Parquet, CSV, JSON and Arrow directly, including data in pandas, without importing it first. It also supports out-of-core processing [1][2][3]. SQLite needs data imported into its own format [2][3].
- **SQL features.** DuckDB has a richer analytical SQL dialect. SQLite supports window functions and CTEs but has fewer advanced analytical features [2][3].
- **Concurrency.** Both are essentially single-writer, multi-reader. Neither is meant for many concurrent writers [2][3].
- **Footprint and maturity.**
  - SQLite's library is under 1 MB, it runs almost everywhere (mobile, IoT), and it is about 24 years old [3].
  - DuckDB's library is around 20 MB and it is about 7 years old [3].
  - DuckDB still claims no external dependencies, ACID transactions, and an MIT license [1].

## Recommendation
- Use **DuckDB** for ad hoc analysis, notebooks (Python/R), file-based ETL, and dashboards over millions of rows.
- Use **SQLite** for app state, small datasets with simple queries, and mobile or edge use.
- Combine them: DuckDB can attach a SQLite database and run analytical queries over it without migration [3].

## Caveats
- The sources are DuckDB's own site, a DataCamp explainer and a vendor blog. I found no neutral, rigorous benchmark.
- The DataCamp page and the DuckDB site differ slightly on dependencies. DataCamp says DuckDB has optional dependencies for Arrow and pandas integration, while DuckDB says the core has none [1][2].

## Sources

1. [Why DuckDB](https://duckdb.org/why_duckdb)
2. [DuckDB vs SQLite: A Complete Database Comparison (DataCamp)](https://www.datacamp.com/blog/duckdb-vs-sqlite-complete-database-comparison)
3. [DuckDB vs SQLite for Analytics (Fastero)](https://fastero.com/blog/duckdb-vs-sqlite-for-analytics-2026)
