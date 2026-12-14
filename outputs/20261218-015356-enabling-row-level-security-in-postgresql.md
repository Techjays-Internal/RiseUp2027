# Enabling Row Level Security in PostgreSQL

**Summary:** Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then add one or more policies with `CREATE POLICY`. Only the table owner can do this [1].

## Steps
1. **Enable RLS on the table**
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
   Once it is enabled, all normal access must be allowed by a policy. If no policy exists, a default-deny applies and no rows are visible or modifiable [1].
2. **Create a policy**
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters which existing rows are visible for SELECT, UPDATE and DELETE.
   - `WITH CHECK` validates rows being inserted or updated. If you omit it, it defaults to the `USING` expression [1][3].
   - `FOR SELECT/INSERT/UPDATE/DELETE/ALL` and `TO role` narrow which commands and roles the policy applies to [1][2].
3. **For apps using a single DB role**, a common pattern is to set a session variable and read it in the policy. Use `SET LOCAL` with transaction-mode poolers [3]:
   ```sql
   CREATE POLICY tenant_isolation ON documents
     USING (tenant_id = current_setting('app.tenant_id', true)::uuid);
   ```
4. **Disable it** with `ALTER TABLE ... DISABLE ROW LEVEL SECURITY`. The policies are kept but ignored [1].

## Gotchas
- Superusers and roles with `BYPASSRLS` always bypass RLS. Table owners bypass it by default unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1][3]. This is the most common reason RLS appears to do nothing. Don't connect your app as a superuser or as the table owner.
- Multiple permissive policies (the default) combine with OR. `AS RESTRICTIVE` policies combine with AND [1][3].
- TRUNCATE and REFERENCES are not subject to row security [1].
- Policies add query overhead, so test performance and make sure policy predicates can use indexes [2].

Sources agree with each other. I only read the truncated beginning of the official docs page, and the Bytebase page lost its code blocks in extraction.

## Sources

1. [PostgreSQL docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [Bytebase: Postgres Row Level Security](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
3. [Rivestack: PostgreSQL row level security practical guide](https://rivestack.io/blog/postgresql-row-level-security)
