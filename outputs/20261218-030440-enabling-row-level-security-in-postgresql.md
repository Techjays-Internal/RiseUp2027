# Enabling Row Level Security in PostgreSQL

**Caveat:** I could not open any page, because fetch_page failed on every attempt. Nothing below is verified against a page I read, so I cite no sources. The points come from search-result snippets from the official PostgreSQL docs (the "Row Security Policies" and "CREATE POLICY" pages) and from my own background knowledge. Check them against the current docs.

## Steps

1. **Enable RLS on the table:**
   ```sql
   ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
   ```
   The docs snippet says that once row security is enabled, all normal access to the table for selecting or modifying rows must be allowed by a policy. The table owner is typically not subject to the policies.

2. **Create one or more policies:**
   ```sql
   CREATE POLICY account_owner ON accounts
     FOR ALL
     TO app_user
     USING (owner = current_user)
     WITH CHECK (owner = current_user);
   ```
   - `USING` filters which existing rows are visible or modifiable.
   - `WITH CHECK` validates new or updated rows.
   - The CREATE POLICY snippet notes that policies only take effect once RLS is enabled on the table.

3. **Optional (from my background knowledge, not verified here):**
   - `ALTER TABLE accounts FORCE ROW LEVEL SECURITY;` makes the policies apply to the table owner too.
   - Superusers and roles with `BYPASSRLS` always bypass RLS.
   - If RLS is enabled and no policy exists, the default is deny: no rows are visible.
   - `ALTER TABLE accounts DISABLE ROW LEVEL SECURITY;` turns it off again.

For multi-tenant apps, a common pattern is `USING (tenant_id = current_setting('app.tenant_id')::int)`.

## Status
The basic commands (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY` and `CREATE POLICY`) are confirmed by official-doc snippets only. The extra details in step 3 are unverified.

## Sources

_No reliable sources were found._
