# Redis vs Valkey for caching (2026) - partial report

**Partial report** - research stopped early (the cost limit for one run was reached).

**Summary:** For plain caching, Redis and Valkey are effectively interchangeable. They share a protocol, commands and clients, and speed is similar. The real differences are licensing, managed-service pricing, and the extra features Redis 8 bundles. Evidence comes from three pages I read: Better Stack [1], Encore [2] and a hands-on test by hostim.dev [3]. I did not open official Redis or Valkey pages, and I read only part of the hostim.dev article, which was truncated.

**Licensing**
- Redis moved from BSD to RSALv2/SSPLv1 in March 2024. Redis 8 (May 2025) added AGPLv3 as a third option [2][3].
- Valkey is a Linux Foundation fork of Redis 7.2.4 under BSD-3, backed by AWS, Google, Oracle and others [1][2][3].
- AGPL asks nothing of you if you run Redis as a cache behind your own app. It matters if you sell Redis as a service or ship a modified Redis in a product [3]. Many companies restrict AGPL by policy [2].

**Performance**
- Vendor claims are each measured against the project's own older versions. Valkey 8.0 claimed 1.19M requests per second, and Redis 8 claimed "up to 2x" [1][3].
- The one independent test I read was a small laptop benchmark by hostim.dev. Both servers reached about 650–700k ops/s with 4 I/O threads. Run-to-run noise exceeded the gap between them [3].
- That test is small (3-byte values, no pipelining), so it doesn't predict results on large servers. The same article cites two vendor benchmarks that disagree. One, from Momento (which runs a Valkey-based service), favours Valkey. The other, from Lavik (which sells its own key-value store), favours Redis. I did not open either one [3].
- Better Stack's "3x" Valkey figure compares Valkey with its own earlier versions, not with Redis. It also says Redis is single-threaded, which is dated, since hostim.dev tested Redis 8 with I/O threads [1][3].
- Valkey 8.1 claimed up to 20% memory savings from a new hash table. This is based on a user anecdote and I did not verify it [1][3].
- Conclusion: if speed is your only reason to switch, the evidence says don't.

**Features**
- Redis 8 bundles JSON, the Query Engine (full-text and vector search), time series, probabilistic types and vector sets in core [2][3].
- Valkey ships modules separately. JSON, Bloom and Search are available (the valkey-bundle image), but the search command set is smaller. Time series and vector sets are missing [2][3].
- Hash field expiration arrived in Redis 7.4 and in Valkey 9.0 [3].
- Better Stack's claim that Valkey has no JSON or vector support is outdated next to the other two sources [1][2][3].

**Pricing and compatibility**
- AWS ElastiCache prices Valkey 20% below Redis OSS for node-based clusters and 33% below for serverless. In-place upgrades from Redis OSS to Valkey are supported. Google Memorystore offers Valkey 9.0 [2].
- redis-py, go-redis, ioredis, Jedis and Lettuce work against Valkey without code changes [2][3]. The hostim.dev test lists small gotchas:
  - Valkey's INFO output reports `redis_version:7.2.4` indefinitely.
  - Client-side caching in redis-py was refused against Valkey.
  - Older go-redis versions fail on `CLUSTER SHARDS` against Valkey 9.1.
  
  The last two are cited from other blogs I did not read [3].
- **Migration trap:** Redis 7.4 and later write data files Valkey cannot read by default. In hostim.dev's test, a stream key written by Redis 8.10 stopped Valkey from loading the snapshot or replicating from it. Migrating from Redis 8 needs testing [3]. I only read part of that section, so the full results are insufficient evidence.

**Recommendation**
- Choose Valkey if you want a BSD-licensed, Linux Foundation-governed server, or your cloud defaults to it and the lower price applies, and you use core data types [2][3].
- Choose Redis 8 if you use its bundled search, time series, vector sets or probabilistic types, or you want to avoid a migration [2][3].

**Caveats:** Both projects release new minor versions every few months, so check versions before relying on these findings. Encore [2] and hostim.dev [3] are not neutral parties. I have no verified data on large-scale benchmarks or on Redis 8's own threading improvements.

## Sources

1. [Valkey vs Redis: How to Choose in 2026 - Better Stack](https://betterstack.com/community/comparisons/redis-vs-valkey/)
2. [Valkey vs Redis in 2026: License, Features and Pricing Compared - Encore](https://encore.dev/articles/valkey-vs-redis)
3. [Valkey vs Redis in 2026: What Is Different and What Breaks When You Switch - hostim.dev](https://hostim.dev/blog/valkey-vs-redis/)
