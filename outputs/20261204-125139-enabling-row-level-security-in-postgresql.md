# Enabling Row Level Security in PostgreSQL

**Summary:** Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then add policies with `CREATE POLICY`. The official docs [1] and two independent guides [2][3] agree on this.

## Steps
1. **Connect as the table owner.** Only the owner can enable or disable row security or add policies [1].
2. **Enable RLS on the table:**
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
3. **Create policies:**
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` decides which existing rows are visible, and which can be updated or deleted.
   - `WITH CHECK` validates rows being inserted or changed. If you omit it, it defaults to the `USING` expression [1][2].
   - You can limit a policy to `FOR SELECT`, `INSERT`, `UPDATE` or `DELETE`, and to specific roles with `TO`. With no role, or with `PUBLIC`, the policy applies to everyone [1].
4. **Test it** with `SET ROLE <user>;` and then query the table [1].

## Things to know
- **Default deny:** If RLS is enabled and the table has no policies, no rows are visible or modifiable [1][3]. Policies have no effect until RLS is enabled.
- **Who bypasses RLS:** Superusers and roles with `BYPASSRLS` always bypass it. Table owners bypass it too, unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1].
- **Combining policies:** Permissive policies, which are the default, are combined with OR. Restrictive policies are combined with AND [1].
- **Turning it off:** `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` keeps your policies but ignores them [1].
- **Single-role applications:** If your app connects with one database role, pass the user or tenant through a session variable. One approach is `set_config('app.tenant_id', ...)` combined with `current_setting()` in the policy [3].
- **Performance:** RLS adds query overhead. Make sure the columns used in policy predicates are indexed, and test with realistic data volumes [2].

**Caveats:** Pages [1] and [3] were truncated when fetched, so I read only part of each. Page [2] was fetched in full, but its code examples did not come through, so I relied on its prose. I did not find any conflicting information.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [Bytebase: Postgres Row Level Security (RLS)](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
3. [OneUptime: How to Use Row-Level Security in PostgreSQL](https://oneuptime.com/blog/post/2026-01-25-use-row-level-security-postgresql/view)
