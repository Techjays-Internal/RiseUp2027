# orders-db (Postgres) problems
Connection pool exhaustion, slow queries, disk full.

Connection pool exhausted
- Signals: "db pool exhausted", db_pool_in_use at the pool size (50), orders-db active_connections high.
- Leak vs load: if traffic (rps) is flat and the pool climbs steadily after a deploy, suspect a connection leak in that deploy. Roll it back. If rps rose sharply, it is load: scale or raise the pool size.

Slow queries
- Signals: "duration: NNNN ms statement: ..." WARNs, orders-db cpu_pct high, slow_queries_per_min up.
- Check recent migrations: a dropped or missing index causes full table scans. Fix by creating the index (`CREATE INDEX CONCURRENTLY ...`).
- If slow queries hit simple lookups (SELECT ... WHERE id = $1) the database may just be overloaded by extra traffic, e.g. when the cache is down. Check the cache first.

Disk full
- Signals: "No space left on device", disk_pct at 100.
- Common cause: WAL segments retained because WAL archiving is failing ("archive command failed"). Fix the archive target, then free space or expand the volume.
