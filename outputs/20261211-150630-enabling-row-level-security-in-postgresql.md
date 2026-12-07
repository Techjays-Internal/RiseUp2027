# Enabling Row Level Security in PostgreSQL

## Summary
Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then define policies with `CREATE POLICY`. Only the table owner can enable or disable RLS or add policies. [1]

## Steps
1. **Enable RLS on the table** [1][2]:
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
   Once it is enabled, all normal access must be allowed by a policy. If the table has no policy, a default-deny rule applies and no rows are visible or modifiable. [1]

2. **Create one or more policies** (example from the PostgreSQL docs) [1]:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters which existing rows are visible. It applies to SELECT, UPDATE and DELETE.
   - `WITH CHECK` validates new or modified rows. If you omit it, it defaults to the `USING` expression. [1]
   - You can restrict a policy to specific commands with `FOR SELECT|INSERT|UPDATE|DELETE`, or to specific roles with `TO`. [1][3]
   - Multiple permissive policies are combined with OR. Restrictive policies are combined with AND. [1]

3. **Test it.** Connect as, or `SET ROLE` to, a non-owner role and query the table. [1][2]

## Caveats
- **Superusers and roles with `BYPASSRLS` always bypass RLS.** Table owners normally bypass it too. To subject the owner to RLS, run `ALTER TABLE ... FORCE ROW LEVEL SECURITY`. [1][2]
- Policies only take effect once RLS is enabled. Creating a policy alone does nothing. [1]
- Running `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` keeps the policies but ignores them. [1]
- `TRUNCATE` and `REFERENCES` are not subject to row security. [1]
- Users still need ordinary `GRANT` privileges on the table. RLS adds to those privileges and doesn't replace them. [1][2]
- If your app connects as a single role, you will need session variables for the policy context. Also check performance on realistic data volumes. [3]

The Bytebase page's text did not include its code snippets, so the SQL above comes from the PostgreSQL docs. I did not verify any claims beyond what the three pages say.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [Neon: PostgreSQL Row-Level Security](https://neon.com/postgresql/administration/row-level-security)
3. [Bytebase: Postgres Row Level Security (RLS)](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
