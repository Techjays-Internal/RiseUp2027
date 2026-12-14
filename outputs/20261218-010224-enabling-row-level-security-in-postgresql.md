# Enabling Row Level Security in PostgreSQL

## Summary
Enabling RLS in PostgreSQL takes two steps. First run `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`. Then add one or more policies with `CREATE POLICY` [1][2].

## Steps
1. **Enable RLS on the table.** Only the table owner can do this [1].
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
2. **Create a policy.** Once RLS is enabled, all normal access must be allowed by a policy. If the table has no policy, a default-deny rule applies and no rows are visible or modifiable [1]. This example is from the official docs [1]:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` decides which existing rows are visible. It applies to SELECT, UPDATE and DELETE.
   - `WITH CHECK` validates new or changed rows. If you omit it, it defaults to the `USING` expression [1][3].
   - `FOR SELECT/INSERT/UPDATE/DELETE/ALL` limits the policy to certain commands. `TO role` limits it to certain roles. With no role, or with PUBLIC, it applies to all users [1].
3. **Test as a non-owner role**, for example with `SET ROLE alice;`, as in the tutorial [2].

## Things to know
- Superusers and roles with `BYPASSRLS` always bypass RLS. Table owners normally bypass it too. To make owners subject to it, run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1][2].
- Multiple permissive policies (the default) are combined with OR. Restrictive policies are combined with AND [1].
- `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` turns RLS off. The policies are kept but ignored [1].
- TRUNCATE and REFERENCES are not subject to row security [1].
- If your app connects through one shared role, policies need session variables for context. RLS also adds some query overhead, so test performance [3].

## Sources
The PostgreSQL docs are the primary source [1]. The Neon tutorial [2] and the Bytebase guide [3] agree with them. I found no conflicts between the sources.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [PostgreSQL Row-Level Security (Neon)](https://neon.com/postgresql/administration/row-level-security)
3. [Postgres Row Level Security (Bytebase)](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
