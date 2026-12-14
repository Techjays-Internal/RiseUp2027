# Enabling Row Level Security in PostgreSQL

## Summary
Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then add policies with `CREATE POLICY`. Only the table owner can do this [1].

## Steps
1. **Enable RLS on the table:**
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
   Once it is enabled, all normal access must be allowed by a policy. If no policy exists, the default is deny, so no rows are visible or modifiable [1][3].

2. **Create a policy:**
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
     USING (manager = current_user);
   ```
   - `USING` filters the rows that already exist (SELECT, UPDATE, DELETE).
   - `WITH CHECK` validates new or modified rows (INSERT, UPDATE). If you omit it, it defaults to the `USING` expression [1][3].
   - `FOR SELECT/INSERT/UPDATE/DELETE/ALL` limits the policy to specific commands. `TO role` limits it to specific roles [1][2].

3. **Multi-tenant apps** often use a session variable [3]:
   ```sql
   CREATE POLICY documents_tenant_isolation ON documents
     USING (tenant_id = current_setting('app.tenant_id', true)::uuid);
   -- per request/transaction:
   SET LOCAL app.tenant_id = '...';
   ```
   Use `SET LOCAL` with transaction-mode connection poolers so the value does not leak to the next request [3].

## Gotchas
- Superusers and roles with `BYPASSRLS` always skip RLS [1].
- Table owners normally skip it too. Use `ALTER TABLE ... FORCE ROW LEVEL SECURITY` to apply it to them as well [1][2].
- Multiple permissive policies combine with OR. Restrictive policies (`AS RESTRICTIVE`) combine with AND [1][3].
- `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` turns it off. This does not delete the policies, and they are ignored while it is off [1].
- Operations on the whole table, such as TRUNCATE and REFERENCES, are not subject to RLS [1].
- Your application should not connect as a superuser or table owner, or RLS will silently not apply [3].
- RLS adds query overhead, so test it with realistic data volumes [2].

I did not find any real conflict between the sources. The bytebase page [2] lost its code blocks when fetched, so I relied on the official docs [1] and the Rivestack guide [3] for the code.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [Bytebase: Postgres Row Level Security (RLS)](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
3. [Rivestack: PostgreSQL row level security (RLS): a practical guide](https://rivestack.io/blog/postgresql-row-level-security)
