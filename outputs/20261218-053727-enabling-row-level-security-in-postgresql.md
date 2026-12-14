# Enabling Row Level Security in PostgreSQL

## Summary
RLS is enabled per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`. After that, you add policies with `CREATE POLICY` [1][2].

## Steps
1. **Enable RLS** (you must be the table owner [1]):
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
2. **Create at least one policy.** With RLS on and no policy, a default-deny rule applies, so no rows are visible or modifiable [1][2]. Example from the PostgreSQL docs [1]:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters existing rows (SELECT/UPDATE/DELETE).
   - `WITH CHECK` validates new or changed rows (INSERT/UPDATE). If you omit it, `USING` is used for both [2].
   - `FOR` limits a policy to ALL, SELECT, INSERT, UPDATE or DELETE. `TO` limits it to roles. The default is all commands and PUBLIC [2].
3. **Multi-tenant apps** often read a session variable in the policy. Set it with `SET LOCAL` when using transaction-mode poolers [3]:
   ```sql
   CREATE POLICY documents_tenant_isolation ON documents
     USING (tenant_id = current_setting('app.tenant_id')::uuid);
   ```

## Gotchas
- Superusers and roles with `BYPASSRLS` always bypass RLS. The table owner normally does too, unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1][3]. Don't connect your app as a superuser or the table owner, or the policies will silently do nothing [3].
- Multiple permissive policies are combined with OR. `AS RESTRICTIVE` policies are combined with AND [1][2].
- `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` turns RLS off. It does not delete the policies; they are ignored [1].
- `TRUNCATE` and `REFERENCES` are not subject to RLS [1].
- RLS adds some query overhead, so test performance and check that your policy expressions can use indexes [4].

The sources agree with each other. I read all four pages, but the bytebase page [4] lost its code blocks in extraction, so I relied on the PostgreSQL docs for the syntax.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [PostgreSQL Docs: CREATE POLICY](https://www.postgresql.org/docs/current/sql-createpolicy.html)
3. [PostgreSQL row level security (RLS): a practical guide (Rivestack)](https://rivestack.io/blog/postgresql-row-level-security)
4. [Postgres Row Level Security (RLS) – Bytebase](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
