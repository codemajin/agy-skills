# Security: Roles, Privileges, RLS, PII, and Auditing

## Contents
1. Role Design (Least Privilege)
2. Schema Privileges (PostgreSQL)
3. MySQL Privileges
4. Row-Level Security (RLS)
5. Authentication and Connections
6. Personally Identifiable Information (PII)
7. Auditing
8. Checklist

## 1. Role Design (Least Privilege)
Key points from the OWASP Database Security Cheat Sheet:
- Never use built-in privileged accounts (`postgres`, `root`, `sa`, `SYS`) from applications; never grant administrative privileges to application accounts.
- **Never make the application account the owner of the database or its objects** (owners can `DROP`, `ALTER`, and `GRANT`, and in PostgreSQL they bypass RLS).
- Use a dedicated account per application/service, restrict connection sources, and separate databases and accounts across dev, staging, and production.
- Grant only required privileges; for sensitive systems, restrict access via column/row permissions or restricted views.
- Least privilege does not prevent SQL injection, but it limits the blast radius if an injection succeeds.

Separate responsibilities into four roles:

| Role | `LOGIN` | Privileges | Purpose |
|---|---|---|---|
| `app_owner` | No | Object owner | Owns objects only; nobody logs in as this role directly |
| `app_migrator` | Yes | Member of `app_owner` | Runs migrations (CI/CD only) |
| `app_rw` | Yes | `SELECT`/`INSERT`/`UPDATE`/`DELETE` on required tables; `USAGE` on sequences | Application runtime |
| `app_ro` | Yes | `SELECT` | Analytics / support |

Execution prerequisite: run this bootstrap DDL once as a superuser (or managed-DB admin role). Thereafter, `app_migrator` runs `SET ROLE app_owner` before executing table DDL.
Never hardcode passwords in files. The `:'migrator_pw'` syntax below is a `psql` variable passed via `psql -v migrator_pw="$MIGRATOR_PW" -v rw_pw=... -v ro_pw=... -f roles.sql` (omitting `-v` causes `syntax error at or near ":"`). If not using `psql`, create the roles without passwords and set them afterward via `\password app_rw` or your secrets manager.

```sql
-- PostgreSQL (run as superuser)
CREATE ROLE app_owner NOLOGIN;
CREATE ROLE app_migrator LOGIN PASSWORD :'migrator_pw' IN ROLE app_owner;
CREATE ROLE app_rw LOGIN PASSWORD :'rw_pw';
CREATE ROLE app_ro LOGIN PASSWORD :'ro_pw';

CREATE SCHEMA app AUTHORIZATION app_owner;
REVOKE ALL ON SCHEMA app FROM PUBLIC;
GRANT USAGE ON SCHEMA app TO app_rw, app_ro;

-- Automatically grant privileges on future objects created by app_owner (migrator runs SET ROLE app_owner before DDL)
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT USAGE, SELECT ON SEQUENCES TO app_rw;          -- only needed for serial (nextval); identity columns only need INSERT (verified on PG18)
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT SELECT ON TABLES TO app_ro;

-- For append-only tables (audit logs), revoke write/delete right after creation (ALTER DEFAULT PRIVILEGES applies at CREATE time, so include REVOKE in the same migration)
REVOKE UPDATE, DELETE, TRUNCATE ON app.audit_events FROM app_rw;
-- Statement timeout guard
ALTER ROLE app_rw SET statement_timeout = '15s';
```
- `pg_read_all_data` / `pg_write_all_data` are predefined roles granting read/write across all tables. Although they do not bypass RLS, their scope is too broad for application use.
- Instead of `ALTER DEFAULT PRIVILEGES`, you can issue explicit per-table `GRANT` statements—often clearer when there are few tables or privileges vary widely per table. Pick one approach and stay consistent.
- **When told "the application connects with a single DB user"**: interpret this as the runtime application using one role (`app_rw`), while still keeping `app_owner` and `app_migrator` separate (making the app the owner allows `DROP`/`ALTER` and bypasses RLS). Omit `app_ro` if there are no analytics/support readers. Document this interpretation in Assumptions.
- Never grant `CREATE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`, `SUPERUSER`, `BYPASSRLS`, or `CREATEROLE` to application roles.
- To hide PII columns from read-only roles, use column-level grants (`GRANT SELECT (id, name) ON app.customers TO app_ro;`) or expose a view.

## 2. Schema Privileges (PostgreSQL)
- Including a schema in `search_path` is equivalent to trusting everyone who holds `CREATE` on that schema (a malicious user could create a same-named function and hijack other users' queries).
- By default `PUBLIC` has `CONNECT` and `TEMPORARY` on new databases. Restrict to needed roles: `REVOKE CONNECT, TEMPORARY ON DATABASE appdb FROM PUBLIC; GRANT CONNECT ON DATABASE appdb TO app_rw, app_ro, app_migrator;`
- Databases freshly created on PostgreSQL 15+ no longer grant `CREATE` on `public` to `PUBLIC`. **Databases upgraded via `pg_upgrade` from PG14 or earlier retain the old grant**, so revoke it explicitly:
```sql
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
```
- Recommended: place application objects in a dedicated schema (`app`) owned by `app_owner`, and set `search_path` explicitly on the role (`ALTER ROLE app_rw SET search_path = app;`).
- On `SECURITY DEFINER` functions, always attach `SET search_path = pg_catalog, app` and revoke `EXECUTE` from `PUBLIC`.

## 3. MySQL Privileges
```sql
CREATE USER 'app_rw'@'10.0.%' IDENTIFIED BY '...';           -- restrict source host
GRANT SELECT, INSERT, UPDATE, DELETE ON appdb.* TO 'app_rw'@'10.0.%';
CREATE USER 'app_migrator'@'10.0.%' IDENTIFIED BY '...';
GRANT CREATE, ALTER, DROP, INDEX, REFERENCES, SELECT, INSERT, UPDATE, DELETE ON appdb.* TO 'app_migrator'@'10.0.%';
CREATE USER 'app_ro'@'10.0.%' IDENTIFIED BY '...';
GRANT SELECT (id, name, created_at) ON appdb.customers TO 'app_ro'@'10.0.%';   -- column-level grant to hide PII
-- To avoid writing passwords in files: CREATE USER ... ACCOUNT LOCK; then ALTER USER ... IDENTIFIED BY ... ACCOUNT UNLOCK;
-- Removing existing 'root'@'%': create new users → switch app connections and verify → DROP USER 'root'@'%' (keep localhost root for admin)
```
- Never grant `GRANT ALL ON *.*`, remote `root@'%'`, `FILE`, `SUPER`, or `PROCESS` to application users (OWASP recommends revoking `FILE` from all users).
- MySQL has no RLS; enforce tenant isolation via application conventions + tenant-scoped views, or DB-per-tenant.
- Enforce TLS with `require_secure_transport=ON`.

## 4. Row-Level Security (RLS)
PostgreSQL RLS mechanics (official documentation):
- After `ENABLE ROW LEVEL SECURITY`, default behavior with no policies is deny-all (no rows visible or modifiable).
- `SUPERUSER` and `BYPASSRLS` roles always bypass RLS. **Table owners also bypass RLS by default** → add `FORCE ROW LEVEL SECURITY` so owners are subject to policies too.
- `USING` governs visibility of existing rows (`SELECT`, `UPDATE`, `DELETE`); `WITH CHECK` governs newly written or modified rows (`INSERT`, `UPDATE`). If `WITH CHECK` is omitted, `USING` is reused.
- Permissive policies combine with `OR`; restrictive policies combine with `AND`.
- `TRUNCATE` and `REFERENCES` are not subject to RLS. `UNIQUE`, PK, and FK checks also bypass RLS (potentially leaking row existence).
- `row_security = off` does not bypass RLS; it raises an error if a query would be filtered (intended for `pg_dump`).

Multitenant RLS template:
```sql
ALTER TABLE app.invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.invoices FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON app.invoices
    FOR ALL
    TO app_rw
    USING      (tenant_id = current_setting('app.tenant_id')::bigint)   -- in production, prefer app.current_tenant_id() below
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::bigint);
```
```sql
-- Application side: set tenant per transaction (SET LOCAL clears on transaction end, preventing leaks across pooled connections)
BEGIN;
SET LOCAL app.tenant_id = '42';      -- derive from authenticated session, never raw request parameters
SELECT ... FROM app.invoices ...;
COMMIT;
```
- `current_setting('app.tenant_id')` raises an error if unset (fails closed). `current_setting('app.tenant_id', true)` returns `NULL` when never set, **but after `SET LOCAL` has been used once on a session, it returns `''` (empty string) after the transaction ends** (verified on PG18). Because `''::bigint` and `''::uuid` raise errors, wrap it with `nullif(..., '')`. Comparisons against `NULL` evaluate to `NULL`, returning zero rows (fails closed):
```sql
CREATE FUNCTION app.current_tenant_id() RETURNS bigint
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::bigint $$;
-- Policy: USING (tenant_id = app.current_tenant_id()) WITH CHECK (tenant_id = app.current_tenant_id())
```
- **The `tenants` table itself**: allow the app to read only its own tenant row (`USING (id = app.current_tenant_id())`). Creating a new tenant (sign-up) happens before a `tenant_id` exists, so handle it with a dedicated narrow role or a `SECURITY DEFINER` function (with `SET search_path` and `EXECUTE` granted only to the required role).
  - **On a `FORCE`-enabled table, even the owner's `SECURITY DEFINER` function cannot write without a matching policy** (rejected by RLS; verified on PG18). Add a policy scoped to the function owner. If you use `INSERT ... RETURNING`, a `SELECT` policy is also required.
```sql
CREATE POLICY tenants_owner_insert ON app.tenants FOR INSERT TO app_owner WITH CHECK (true);
CREATE FUNCTION app.create_tenant(p_name text) RETURNS bigint
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, app AS $$
DECLARE v_id bigint;
BEGIN
  v_id := nextval(pg_get_serial_sequence('app.tenants', 'id'));
  INSERT INTO app.tenants (id, name) OVERRIDING SYSTEM VALUE VALUES (v_id, p_name);  -- avoids RETURNING so no SELECT policy is needed
  RETURN v_id;
END $$;
REVOKE EXECUTE ON FUNCTION app.create_tenant(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.create_tenant(text) TO app_rw;
```
- Do not attach `SET search_path` to small non-`SECURITY DEFINER` SQL helper functions called in policies (like `app.current_tenant_id()`): doing so prevents inlining and slows down per-row evaluation. Instead, schema-qualify references inside the function (e.g., `pg_catalog.current_setting`).
- Views execute with their owner's privileges by default and can bypass RLS; on PostgreSQL 15+, create views with `WITH (security_invoker = true)`.
- Always test RLS as the application role (`SET ROLE app_rw`). Testing as the owner or superuser bypasses RLS and gives false confidence.
- Index every tenant table with `tenant_id` as the leading column (the RLS predicate applies to every query).
- RLS is one layer of defense in depth; application-level authorization (verifying which user belongs to which tenant) is still required.

## 5. Authentication and Connections
- PostgreSQL: use `scram-sha-256`. PostgreSQL 18 deprecates MD5 passwords (setting one emits a warning; slated for removal). Set `password_encryption = 'scram-sha-256'`. PG18 also adds `oauth` authentication.
- Never use TCP `trust` authentication in production.
- Require TLS 1.2+ with client verification of the server certificate (`sslmode=verify-full` on PostgreSQL).
- Never commit credentials in source code or migration files; inject them via environment variables or a secrets store.

## 6. Personally Identifiable Information (PII)
Design pattern:
1. **Minimization**: Do not store unnecessary PII columns. Define retention periods and include automated purge jobs in the design.
2. **Separation**: Isolate PII into dedicated tables (ideally in a dedicated schema) referenced by surrogate keys from core tables. Hide the PII schema from analytics roles.
3. **Encryption**: Base the decision on breach impact vs. need to search/join in the DB. Emails, phones, and addresses are typically protected by separation and privileges, with encryption optional (often needed for search). Highly sensitive fields (national IDs, bank account numbers, medical records, ID documents) should be encrypted in the application before storage using envelope encryption (data keys wrapped by a master key in an external KMS) and authenticated encryption (e.g., AES-256-GCM).
   - If equality lookups on an encrypted column are needed, store an HMAC blind index in a separate column.
   - If using `pgcrypto` inside the DB, verify that keys cannot leak into SQL statements or query logs.
4. **Erasure**: Per-subject data keys can be destroyed to render ciphertext unreadable (crypto-shredding), but plaintext in logs, backups, or replicas is not covered and this does not guarantee regulatory compliance on its own.
5. **Passwords**: Never encrypt passwords in the DB; hash them in the application using Argon2id or similar (see `secure-coding` skill).

```sql
CREATE SCHEMA pii AUTHORIZATION app_owner;
-- Example: encrypted phone column (when required by policy; plaintext + separation like email is also valid)
CREATE TABLE pii.customer_contacts (
    tenant_id    bigint NOT NULL,
    customer_id  bigint NOT NULL,
    email        text   NOT NULL,
    phone_enc    bytea,                   -- application-encrypted ciphertext
    phone_hmac   bytea,                   -- blind index for equality lookup
    PRIMARY KEY (tenant_id, customer_id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES app.customers (tenant_id, id) ON DELETE CASCADE
);
REVOKE ALL ON SCHEMA pii FROM PUBLIC;
GRANT USAGE ON SCHEMA pii TO app_rw;       -- NOT granted to app_ro
```

## 7. Auditing
- **Database-level auditing** (PostgreSQL): use `pgAudit`. `log_statement = all` omits details needed for auditing (e.g., statements executed inside `DO` blocks).
  - Session auditing: e.g., `pgaudit.log = 'write, ddl, role'`
  - Object auditing: assign an auditor role to `pgaudit.role` and `GRANT` permissions on audited tables to that role
- **Business-level auditing** (who changed what): append-only audit table ([multitenancy-and-history.md](multitenancy-and-history.md)) with `UPDATE` and `DELETE` revoked from application roles.
- Audit logs contain PII too—define retention periods and access controls.

## 8. Checklist
- [ ] Application DB user is neither owner nor superuser and has no `GRANT ALL`
- [ ] Owner, migrator, application, and read-only roles are separated
- [ ] `CREATE` on `public` schema is revoked from `PUBLIC` (including upgraded DBs); `search_path` is explicit
- [ ] Shared-DB multitenancy enables both `ENABLE` and `FORCE` RLS with `USING` and `WITH CHECK`; tenant context uses `SET LOCAL`
- [ ] Uniqueness constraints include `tenant_id`
- [ ] PII is separated and hidden from analytics roles; sensitive columns are encrypted or have a documented rationale not to be
- [ ] No plaintext or reversibly encrypted password columns exist
- [ ] Auditing covers both DB operations and business changes as required
- [ ] No credentials in the repository; TLS is enforced

Sources: https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html,
https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html,
https://www.postgresql.org/docs/current/ddl-schemas.html, https://www.postgresql.org/docs/current/ddl-rowsecurity.html,
https://www.postgresql.org/docs/current/predefined-roles.html, https://www.postgresql.org/docs/18/release-18.html,
https://wiki.postgresql.org/wiki/Don't_Do_This, https://github.com/pgaudit/pgaudit,
https://www.mongodb.com/docs/upcoming/core/csfle/tutorials/right-to-erasure/ (limitations of crypto-shredding)
