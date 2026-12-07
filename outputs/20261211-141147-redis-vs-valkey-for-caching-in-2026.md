# Redis vs Valkey for caching in 2026

**Summary:** For a plain cache, Redis and Valkey are close to interchangeable in 2026. They share a protocol and core commands, and measured speed is about equal. What decides the choice is licence, which managed service you use (and its price), and whether you need Redis 8's built-in extras. All three sources are secondary, and two of them have commercial interests (AceMQ sells support for both, Encore is an infrastructure vendor). Only [1] reports its own hands-on test.

**Licensing**
- Redis moved to RSALv2/SSPLv1 in March 2024 (7.4). Valkey was forked from Redis 7.2.4 under the Linux Foundation and uses BSD-3-Clause. Redis 8 (1 May 2025) added AGPLv3 as a third option, so Redis is OSI open source again [1][3].
- Using Redis internally as a cache is not affected by any of these licences. They matter if you modify the server and offer it over a network, sell it as a service, or work under a no-AGPL policy [2][3].

**Performance**
- In one laptop test, Redis 8.10.3 and Valkey 9.1.3 were within noise of each other (about 650–700k ops/s with 4 I/O threads) [1].
- Vendor figures are not head-to-head. Valkey's 1.19M rps and Redis's "up to 2x" are each measured against the project's own older version [1][3].
- Third-party vendor benchmarks conflict. One favoured Valkey and one favoured Redis, as reported in [1]. If speed is the only reason to switch, the evidence doesn't support it.

**Features**
- Redis 8 builds JSON, the Query Engine, time series, five probabilistic types and vector sets (beta) into the core [2][3].
- Valkey ships JSON, Bloom, Search and LDAP as modules in its bundle image. It has no time series or vector sets and only a partial query engine [1].
- Valkey's work has gone into threading, memory and operations:
  - 8.0 added async I/O threading.
  - 9.0 added atomic slot migration, hash field expiration and numbered databases in cluster mode.
  - 9.1 reduced per-key memory overhead [3].
- For caching with core data types, both are sufficient.

**Managed services and cost**
- ElastiCache for Valkey is priced 20% below Redis OSS on node-based clusters and 33% below on serverless. In-place upgrades from Redis OSS are supported [2][3].
- MemoryDB for Valkey is 30% cheaper than for Redis OSS [3].
- Google Memorystore offers Valkey [2][3].
- Azure runs Redis Enterprise software (Azure Managed Redis), and Azure Cache for Redis is being retired [3].

**Migration caveats**
- From Redis 7.2 or earlier, the move is effectively an upgrade. Data files from Redis 7.4 and later do not load in Valkey by default [1][3].
- In one test, a Redis 8.10 stream key broke loading and replication even in relaxed mode [1].
- Valkey reports `redis_version` as 7.2.4. Some client features, such as redis-py client-side caching, and older go-redis versions had small issues [1].

**Recommendation:** Choose Valkey for a managed or self-hosted cache using core types, especially on AWS or GCP, or if you want a permissive licence. Choose Redis 8 if you use its search, JSON, time series or vector features, are already on Redis 8 data, or use Redis Cloud or Azure.

**Uncertainty:** Benchmarks are small-scale or vendor-run, and versions and prices change quickly. I did not read the primary project docs.

## Sources

1. [Valkey vs Redis in 2026: What Is Different and What Breaks When You Switch](https://hostim.dev/blog/valkey-vs-redis/)
2. [Valkey vs Redis in 2026: License, Features and Pricing Compared](https://encore.dev/articles/valkey-vs-redis)
3. [Valkey vs Redis in 2026: Licenses, Features, Cloud Support](https://acemq.com/compare/valkey-vs-redis/)
