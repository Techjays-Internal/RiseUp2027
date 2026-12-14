# Enabling Row Level Security in PostgreSQL

## Summary
RLS is enabled per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`. After that you add policies with `CREATE POLICY`. Only the table owner can do both [1].

## Steps
1. **Enable RLS on the table** (as the table owner):
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
   With RLS enabled and no policy, a default-deny policy applies. Ordinary users then see no rows and can't modify any [1][3].

2. **Create a policy.** This example comes from the PostgreSQL docs [1]:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters which existing rows are visible, for SELECT, UPDATE and DELETE.
   - `WITH CHECK` validates rows being inserted or updated. If you omit it, `USING` is applied to writes as well [1][3].
   - `FOR SELECT/INSERT/UPDATE/DELETE/ALL` and `TO role` narrow the policy's scope. With no role specified, the policy applies to everyone [1].

3. **Tenant-style context.** For web apps that use one database role, a common pattern is a session variable. Set it with `SET LOCAL app.tenant_id = '...'` (use `SET LOCAL` behind transaction-mode poolers). Then reference it in the policy with `current_setting('app.tenant_id', true)` [3].

4. **Disable RLS if needed.** Use `ALTER TABLE ... DISABLE ROW LEVEL SECURITY`. Existing policies are kept but ignored [1].

## Gotchas
- Superusers and roles with `BYPASSRLS` always bypass RLS. Table owners bypass it too, unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1][3]. This is a common reason RLS appears to do nothing.
- Multiple permissive policies (the default) are combined with OR. Restrictive policies are combined with AND [1][3].
- `TRUNCATE` and `REFERENCES` are not subject to RLS [1].
- RLS adds some query overhead, so make sure policy predicates can use indexes and test with realistic data [2].

Sources are the official PostgreSQL docs [1] plus two third-party guides [2][3]. They agree with each other.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [Bytebase: Postgres Row Level Security](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
3. [Rivestack: PostgreSQL row level security practical guide](https://rivestack.io/blog/postgresql-row-level-security)
