# How to enable Row Level Security in PostgreSQL

## Short answer

Row Level Security (RLS) is enabled per table with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, and then you add one or more policies with `CREATE POLICY`. Once RLS is on, a role subject to it can only see or modify rows that a policy allows [1][2].

```sql
-- 1. Create the table
CREATE TABLE accounts (manager text, company text, contact_email text);

-- 2. Turn on RLS for the table
ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;

-- 3. Add a policy (USING filters rows; it also acts as WITH CHECK for writes)
CREATE POLICY account_managers ON accounts TO managers
    USING (manager = current_user);
```

This is the example from the official PostgreSQL manual, which says the policy lets only members of the `managers` role access rows for their own accounts [1].

## Key points

- **Enabling alone locks rows down.** With RLS on and no policy, the default is deny: no rows are visible or updatable [1][2].
- **Policy syntax.** `CREATE POLICY name ON table [AS PERMISSIVE|RESTRICTIVE] [FOR ALL|SELECT|INSERT|UPDATE|DELETE] [TO role ...] [USING (...)] [WITH CHECK (...)]`. Policies default to all commands and all roles (`PUBLIC`) [2].
- **USING** controls which existing rows are visible or modifiable; **WITH CHECK** controls which new or updated rows are allowed (an error is raised if it fails). If WITH CHECK is omitted on ALL or UPDATE policies, USING is used for both [1][2].
- **Multiple permissive policies combine with OR**; **restrictive policies combine with AND**. If only restrictive policies exist, no rows are accessible [2].
- **Table owners and superusers bypass RLS by default**, as do roles with `BYPASSRLS`. Use `ALTER TABLE ... FORCE ROW LEVEL SECURITY` to subject the owner to policies [1][3]. This is a common reason RLS appears to do nothing in testing [3].
- **Privileges still apply.** RLS filters rows on top of normal `GRANT`s; it does not replace them [1].
- **Only the table owner** can enable/disable RLS or create, alter or drop policies [1].
- **Disabling** with `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` leaves policies defined but ignored [1].
- `TRUNCATE` and `REFERENCES` are not subject to RLS [1].

## Multi-tenant pattern (common use)

A typical setup sets a per-connection value and reads it in the policy:

```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;

CREATE POLICY documents_tenant_isolation ON documents
  FOR ALL
  USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

-- Per transaction (safe with connection poolers):
SET LOCAL app.tenant_id = '550e8400-e29b-41d4-a716-446655440000';
```

A practitioner guide recommends `SET LOCAL` rather than `SET` with transaction-mode poolers so the value doesn't carry over to the next request, and `current_setting(..., true)` with `NULLIF` to avoid errors when the variable is unset [3]. A third-party tutorial uses a similar pattern [4], but it also suggests deriving the user ID from `application_name` and labels that approach "less secure" [4]; I would avoid it.

## Checklist

1. Use a non-superuser application role; don't connect as a superuser or `BYPASSRLS` role [1][3].
2. Grant the app role the normal table privileges it needs.
3. `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;`
4. `CREATE POLICY ...` for each command the app needs.
5. Add `FORCE ROW LEVEL SECURITY` if the table owner also connects through the app [1].
6. Test as the app role (e.g., `SET ROLE app_role;`) to confirm the returned rows are correct.

## Caveats

- The PostgreSQL manual pages I read were the current (version 19) docs; the RLS guide and tutorial are secondary sources. I could not find a third independent tutorial to cross-check the examples, so treat the blog code as illustrative and test it.
- The OneUptime page contained no instructions aimed at the reader beyond its tutorial content; I did not follow any of its links.

## Sources

[1] PostgreSQL Documentation, "5.10. Row Security Policies": https://www.postgresql.org/docs/current/ddl-rowsecurity.html
[2] PostgreSQL Documentation, "CREATE POLICY": https://www.postgresql.org/docs/current/sql-createpolicy.html
[3] Rivestack, "PostgreSQL row level security (RLS): a practical guide": https://rivestack.io/blog/postgresql-row-level-security
[4] OneUptime, "How to Use Row-Level Security in PostgreSQL": https://oneuptime.com/blog/post/2026-01-25-use-row-level-security-postgresql/view

## Sources

1. [PostgreSQL Documentation: 5.10. Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
2. [PostgreSQL Documentation: CREATE POLICY](https://www.postgresql.org/docs/current/sql-createpolicy.html)
3. [PostgreSQL row level security (RLS): a practical guide](https://rivestack.io/blog/postgresql-row-level-security)
4. [How to Use Row-Level Security in PostgreSQL](https://oneuptime.com/blog/post/2026-01-25-use-row-level-security-postgresql/view)
