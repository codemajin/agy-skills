# Constraints and Indexes

## Contents
1. NOT NULL
2. CHECK
3. UNIQUE
4. Foreign Keys and ON DELETE
5. EXCLUDE and Periods
6. Baseline Indexes
7. DBMS-Specific Notes
8. Example: Fully Constrained Table

## 1. NOT NULL
- Default to `NOT NULL`. If a column allows `NULL`, define a single clear meaning for `NULL` (undecided, not applicable, unknown) and document it with `COMMENT ON`.
- If both "undecided" and "not applicable" are possible, do not overload `NULL` with two meanings—use a status column or a separate table.
- In PostgreSQL, `NOT NULL` is equivalent to `CHECK (col IS NOT NULL)` but more efficient. Starting in PostgreSQL 18, `NOT NULL` constraints can be named.

## 2. CHECK
- A `CHECK` constraint passes when the expression evaluates to `true` **or `NULL`**. Add `NOT NULL` if `NULL` must be rejected.
- Do not reference other rows or other tables inside `CHECK` (unsupported in PostgreSQL and can break dump/restore). Enforce cross-row rules with `UNIQUE`, `EXCLUDE`, or FKs, and use triggers only when necessary.
- Rules comparing old and new values (state transitions, immutability after issuance) cannot be expressed in `CHECK`; use a `BEFORE UPDATE` trigger:
```sql
CREATE FUNCTION app.invoices_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status <> 'draft' AND (NEW.total, NEW.customer_id) IS DISTINCT FROM (OLD.total, OLD.customer_id) THEN
    RAISE EXCEPTION 'issued invoice % cannot be modified', OLD.id USING ERRCODE = 'check_violation';
  END IF;
  IF (OLD.status, NEW.status) NOT IN (('draft','draft'),('draft','issued'),('issued','issued'),('issued','paid'),('issued','void'),('paid','paid'),('void','void')) THEN
    RAISE EXCEPTION 'invalid status transition % -> %', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER invoices_guard BEFORE UPDATE ON app.invoices FOR EACH ROW EXECUTE FUNCTION app.invoices_guard();
```
- Keep expressions immutable. Comparing against `now()` (e.g., "must be in the future") only checks at insert time; enforce that in the application or a trigger instead of `CHECK`.
- Common patterns:
```sql
amount       numeric(19,4) NOT NULL CHECK (amount >= 0),
currency     text          NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),   -- MySQL: see collation note in section 7; SQLite: GLOB '[A-Z][A-Z][A-Z]'
email        text          NOT NULL CHECK (email = lower(email) AND position('@' in email) > 1),
starts_at    timestamptz   NOT NULL,
ends_at      timestamptz   NOT NULL,
CONSTRAINT period_valid CHECK (ends_at > starts_at),
-- Status and column correlation (paid requires paid_at)
CONSTRAINT paid_has_timestamp CHECK ((status = 'paid') = (paid_at IS NOT NULL))
```
- Always name constraints so error messages and migrations can reference them cleanly.

## 3. UNIQUE
- Add `UNIQUE` for natural keys and business uniqueness rules (per-tenant email, per-tenant invoice number).
- In multitenant schemas, scope uniqueness by tenant: `UNIQUE (tenant_id, email)`.
- Case-insensitive uniqueness: in PostgreSQL, use an expression index `UNIQUE (lower(email))` or normalize on write and enforce with `CHECK`.
- `NULL` handling: by default `NULL`s are distinct, allowing duplicate rows containing `NULL`. PostgreSQL 15+ supports `UNIQUE NULLS NOT DISTINCT`. Behavior differs across DBMSs—be careful when porting.
- On soft-deleted tables, use a partial `UNIQUE` index (PostgreSQL and SQLite):
```sql
CREATE UNIQUE INDEX users_email_active_key ON users (tenant_id, lower(email)) WHERE deleted_at IS NULL;
```
  MySQL has no partial indexes; see the Soft Delete section in [antipatterns.md](antipatterns.md).

## 4. Foreign Keys and ON DELETE
Explicitly specify `ON DELETE` on every FK and index the child-side columns.

| Action | Meaning | When to Choose |
|---|---|---|
| `NO ACTION` (default) | Checked at statement end; can be `DEFERRABLE` | Independent entities (customer and invoice) when deferred checking is needed |
| `RESTRICT` | Rejects immediately; not deferrable | Independent entities when deferral is not needed |
| `CASCADE` | Deletes child rows too | Dependent components that cannot exist without the parent (invoice and line items) |
| `SET NULL` / `SET DEFAULT` | Sets child columns to `NULL`/default (PG15+ supports a column list for partial nulling) | Optional relationships (clearing assignee when a user leaves) |

- Deep `CASCADE` chains can wipe large amounts of data in a single delete. Avoid `CASCADE` on auditable business data (invoices, transactions); use `RESTRICT` and make deletion steps explicit.
- Composite FKs bypass validation if any column is `NULL` (`MATCH SIMPLE`). To prevent that, make the columns `NOT NULL` or use `MATCH FULL`.
- The referenced columns must form a PK or `UNIQUE` constraint (or non-partial `UNIQUE` index).
- **Indexes**: PostgreSQL, SQLite, and SQL Server do not automatically index child-side FK columns. Without an index, deleting or updating a parent row scans the child table—so almost always create an index. If the FK column is the leading column of a composite PK, that PK index suffices.
```sql
CREATE TABLE invoice_items (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invoice_id  bigint NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    product_id  bigint NOT NULL REFERENCES products (id) ON DELETE RESTRICT,
    ...
);
CREATE INDEX invoice_items_invoice_id_idx ON invoice_items (invoice_id);
CREATE INDEX invoice_items_product_id_idx ON invoice_items (product_id);
```
- Finding missing FK indexes in an existing PostgreSQL database:
```sql
SELECT c.conrelid::regclass AS child_table, c.conname, pg_get_constraintdef(c.oid)
FROM pg_constraint c
WHERE c.contype = 'f'
  AND NOT EXISTS (
    SELECT 1 FROM pg_index i
    WHERE i.indrelid = c.conrelid
      AND (i.indkey::int2[])[0:cardinality(c.conkey)-1] @> c.conkey
  );
```
  (Simplified check verifying whether FK columns appear in the leading portion of an index; does not strictly check column order.)

## 5. EXCLUDE and Periods
- Prevent overlapping ranges (e.g., double-booking a room) declaratively with `EXCLUDE` in PostgreSQL. Combining scalar columns with ranges requires the `btree_gist` extension:
```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE room_bookings (
    room_id  bigint    NOT NULL REFERENCES rooms (id),
    during   tstzrange NOT NULL CHECK (NOT isempty(during)),
    EXCLUDE USING gist (room_id WITH =, during WITH &&)
);
-- PostgreSQL 18+ also supports temporal PKs: PRIMARY KEY (room_id, during WITHOUT OVERLAPS)
```
- PostgreSQL 18 adds `PERIOD` foreign keys (requiring the child's validity period to fall within the parent's). On PostgreSQL 17 and earlier, this requires triggers.

## 6. Baseline Indexes
At schema-design time, create only the following; defer performance tuning until you inspect real queries:
- PK and `UNIQUE` (created automatically by constraints)
- Child-side FK columns (section 4)
- In multitenant schemas, composite indexes led by `tenant_id` (supporting RLS predicates and primary lookups)
- Partial indexes with `WHERE deleted_at IS NULL` for soft-deleted tables
- Keep non-unique composite indexes to 3 columns or fewer as a guideline; place equality columns before range columns
- Unused indexes slow down writes—do not add speculative "just in case" indexes

## 7. DBMS-Specific Notes
- **MySQL**: Versions before 8.0.16 silently ignore `CHECK` constraints—always verify the version.
  - **Collation**: The default `utf8mb4_0900_ai_ci` is case-insensitive, so `CHECK (email = LOWER(email))` always evaluates to true and `REGEXP_LIKE(cur, '^[A-Z]{3}$')` also matches lowercase (verified on MySQL 8.4). For case-sensitive `CHECK` rules, use `COLLATE utf8mb4_bin` on the column or `REGEXP_LIKE(x, '^[A-Z]{3}$', 'c')`.
  - **CHECK and FK referential actions**: Columns modified by FK referential actions (`ON DELETE SET NULL` / `SET DEFAULT`, `ON UPDATE CASCADE`, etc.) cannot be used in `CHECK` constraints (`ERROR 3823`). `ON DELETE CASCADE` removes the whole row and can be combined with `CHECK` (verified on 8.4). InnoDB automatically creates an index on FK columns if none exists. Ensure `sql_mode` includes `STRICT_TRANS_TABLES`, or out-of-range values will be silently truncated.
- **SQLite**: FKs are disabled by default. Execute `PRAGMA foreign_keys = ON;` on every connection (cannot be changed inside a multi-statement transaction and is silently ignored there); configure this in ORM connection hooks. Use `STRICT` tables to enforce data types.
- **PostgreSQL**: `UNIQUE`, PK, and FK checks bypass RLS. Include `tenant_id` in uniqueness scopes so the existence of another tenant's data cannot be inferred.

## 8. Example: Fully Constrained Table
```sql
CREATE TABLE app.invoices (
    tenant_id    bigint        NOT NULL REFERENCES app.tenants (id) ON DELETE RESTRICT,
    id           bigint        GENERATED ALWAYS AS IDENTITY,
    customer_id  bigint        NOT NULL,
    number       text          NOT NULL CHECK (char_length(number) BETWEEN 1 AND 32),
    status       text          NOT NULL DEFAULT 'draft' REFERENCES app.invoice_statuses (code),
    currency     text          NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    total        numeric(19,4) NOT NULL DEFAULT 0 CHECK (total >= 0),
    issued_at    timestamptz,                              -- NULL = not yet issued
    created_at   timestamptz   NOT NULL DEFAULT now(),
    updated_at   timestamptz   NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id),
    UNIQUE (tenant_id, number),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES app.customers (tenant_id, id) ON DELETE RESTRICT,
    CONSTRAINT invoices_issued_check CHECK ((status = 'draft') = (issued_at IS NULL))
);
CREATE INDEX invoices_tenant_customer_idx ON app.invoices (tenant_id, customer_id);
```

Sources: https://www.postgresql.org/docs/current/ddl-constraints.html, https://www.postgresql.org/docs/18/release-18.html,
https://www.postgresql.org/docs/current/ddl-rowsecurity.html, https://sqlite.org/foreignkeys.html,
https://dev.mysql.com/doc/refman/8.4/en/create-table-check-constraints.html, https://github.com/ankane/strong_migrations (3-column index guideline)
