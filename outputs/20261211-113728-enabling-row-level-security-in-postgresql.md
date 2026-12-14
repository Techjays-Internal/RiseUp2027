# Enabling Row Level Security in PostgreSQL

## Summary
Enable RLS per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then define policies with `CREATE POLICY`. Only the table owner can do this [1].

## Steps
1. **Enable RLS on the table**
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
2. **Create policies** (example from the PostgreSQL docs) [1]:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters which existing rows are visible or modifiable. `WITH CHECK` validates new or modified rows. If you omit it, it defaults to the `USING` expression [1][3].
   - Policies can target `ALL`, `SELECT`, `INSERT`, `UPDATE` or `DELETE`, and specific roles. With no role given, the policy applies to everyone [1][3].
3. Users still need ordinary `GRANT` privileges. RLS applies on top of them [1][2].

## Key behaviors
- **Default deny:** once RLS is enabled, a table with no policy shows and allows no rows [1].
- **Policy combination:** multiple policies are OR'd if permissive (the default) and AND'd if restrictive [1].
- **Bypass:** superusers and roles with `BYPASSRLS` always bypass RLS. Table owners bypass it unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY` [1][2].
- **Disable:** `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` ignores the policies without deleting them [1].
- **Not covered:** `TRUNCATE` and `REFERENCES` are not subject to RLS [1].
- **Application connections:** if your app connects through a single role, you need session variables (for example `current_setting(...)`) to carry the user context. Also test performance and indexes [3].
- **Testing:** test as a non-owner, non-superuser role (`SET ROLE alice;`) [1][2].

## Conflict note
The Bytebase guide [3] suggests superusers bypass RLS "unless you use FORCE". The official docs [1] say superusers always bypass it, and FORCE applies only to table owners. I followed the official docs.

## Sources

1. [PostgreSQL Docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [PostgreSQL Row-Level Security - Neon](https://neon.com/postgresql/administration/row-level-security)
3. [Postgres Row Level Security (RLS) - Bytebase](https://www.bytebase.com/reference/postgres/how-to/postgres-row-level-security/)
