# Enabling Row Level Security in PostgreSQL

## Summary
Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then add policies with `CREATE POLICY`. Without a policy, a default-deny rule applies. [1]

## Steps
1. **Enable RLS on the table.** Only the table owner can do this and add policies. [1]
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
2. **Create policies.** This example is from the official docs. [1]
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters existing rows (SELECT/UPDATE/DELETE).
   - `WITH CHECK` validates new or modified rows (INSERT/UPDATE). If you omit it, `USING` is applied to both. [1][2]
   - Policies can target specific commands (`FOR SELECT`, etc.) or roles (`TO role`). If no role is given, the policy applies to all users. [1]
3. **Disable RLS** with `ALTER TABLE ... DISABLE ROW LEVEL SECURITY`. Existing policies are kept but ignored. [1]

## Things to watch
- **Default deny:** after you enable RLS and before you add any policy, affected roles see no rows. [1][3]
- **Who bypasses RLS:**
  - Superusers and roles with `BYPASSRLS` always bypass it.
  - Table owners bypass it too, unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY`. [1]
  - Test with a non-owner, non-superuser role, because a test as owner or superuser will make RLS look like it does nothing.
- **Multiple policies:** permissive policies (the default) combine with OR. Restrictive policies (`AS RESTRICTIVE`) combine with AND. [1][3]
- **Multi-tenant apps:** a common pattern is to set a session variable per request and read it in the policy, e.g. `USING (tenant_id = current_setting('app.tenant_id', true)::uuid)`. Use `SET LOCAL` when behind a transaction-mode pooler. [3]
- **Performance:** policy predicates are added to query plans, so make sure they can use indexes. [2]
- **Not covered:** `TRUNCATE` and `REFERENCES` are not subject to row security. [1]

Sources agree with each other. I only read the truncated first part of the official page and the Rivestack page, so details I didn't see, such as version-specific behaviour, are not covered.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [Bytebase: Postgres Row Level Security (RLS)](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
3. [Rivestack: PostgreSQL row level security (RLS): a practical guide](https://rivestack.io/blog/postgresql-row-level-security)
