# Enabling Row Level Security in PostgreSQL

**Summary:** Run `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, then add policies with `CREATE POLICY`. This answer comes from the official PostgreSQL documentation [1].

**Steps**
1. Enable RLS on the table. You must be the table owner to do this:
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
2. Create one or more policies:
   ```sql
   CREATE POLICY account_managers ON accounts TO managers
       USING (manager = current_user);
   ```
   - `USING` filters the rows that existing-row commands can see: SELECT, UPDATE and DELETE.
   - `WITH CHECK` validates rows being written by INSERT or UPDATE. If you omit it, it defaults to the `USING` expression.
   - You can limit a policy to a command with `FOR SELECT|INSERT|UPDATE|DELETE|ALL`. You can limit it to roles with `TO role`. If you give no role, the policy applies to everyone (PUBLIC).
3. Optionally, make the table owner subject to RLS too:
   ```sql
   ALTER TABLE accounts FORCE ROW LEVEL SECURITY;
   ```
4. To disable RLS, run `ALTER TABLE ... DISABLE ROW LEVEL SECURITY`. The policies are kept but ignored. Use `ALTER POLICY` and `DROP POLICY` to change or remove policies [1].

**Things to know** [1]
- If RLS is enabled and no policy exists, the default is deny: no rows are visible or modifiable.
- Superusers and roles with the `BYPASSRLS` attribute always bypass RLS. Table owners bypass it too, unless you use `FORCE`.
- Multiple permissive policies, which are the default, are combined with OR. Restrictive policies are combined with AND.
- TRUNCATE and REFERENCES are not subject to RLS.
- Users still need ordinary GRANT privileges on the table. RLS adds to those privileges and doesn't replace them.
- Test the setup, for example with `SET ROLE`, to confirm it behaves as you expect.

## Sources

1. [PostgreSQL docs: 5.10 Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
