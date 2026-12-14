# Enabling Row Level Security in PostgreSQL

## Summary
Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then add policies with `CREATE POLICY`. Only the table owner can do this [1].

## Steps
1. **Enable RLS on the table** [1][3]:
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
2. **Create policies.** Policies only take effect once RLS is enabled [2]. Once it is enabled, any table with no policy is default-deny, so no rows are visible or modifiable [1][2]. Example from the PostgreSQL docs [1]:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters existing rows (SELECT/UPDATE/DELETE) [2].
   - `WITH CHECK` validates new or changed rows (INSERT/UPDATE). If you omit it, `USING` is used for that purpose too [1][2].
   - You can scope a policy with `FOR SELECT|INSERT|UPDATE|DELETE|ALL` and `TO role` [2].
3. **Test as a different role**, e.g. `SET ROLE user_name;` and then run queries [3].
4. **Disable it if needed** with `ALTER TABLE ... DISABLE ROW LEVEL SECURITY`. The policies are kept but ignored [1].

## Caveats
- Superusers and roles with `BYPASSRLS` always bypass RLS. Table owners normally bypass it too, unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1]. Test with a non-owner role.
- Multiple permissive policies are combined with OR. Restrictive policies are combined with AND, and you need at least one permissive policy for access to exist at all [1][2].
- TRUNCATE and REFERENCES are not subject to RLS [1].
- If your app connects with a single role, RLS needs session context variables [4]. Also check the performance impact and index your policy predicates [4].
- The w3resource page [3] says `FORCE ROW LEVEL SECURITY` is what "enables" a policy. This is misleading. `ENABLE` is what activates RLS, and `FORCE` only extends it to the table owner [1].

## Sources
Cited by number in the text above.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [PostgreSQL Docs: CREATE POLICY](https://www.postgresql.org/docs/current/sql-createpolicy.html)
3. [w3resource: How to enable and use Row-Level Security in PostgreSQL](https://www.w3resource.com/PostgreSQL/snippets/postgresql-row-level-security.php)
4. [Bytebase: Postgres Row Level Security (RLS)](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
