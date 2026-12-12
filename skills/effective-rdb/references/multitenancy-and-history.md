# Multitenancy and History

## Contents
1. Choosing a Tenancy Model
2. Shared-DB Design (`tenant_id`)
3. History and Auditing
4. Standard Columns

## 1. Choosing a Tenancy Model
Comparison based on Azure SQL Multitenant SaaS patterns:

| Model | Typical Scale | Tenant Isolation | Cost per Tenant | Development | Operations |
|---|---|---|---|---|---|
| Dedicated app + DB per tenant | 1 to hundreds | High | High | Low | Simple individually, hard at scale |
| DB-per-tenant (shared app) | Up to ~100k | High | Low (resource pools) | Low | Low to medium |
| Shared DB (sharded if needed) | Virtually unlimited | Low | Lowest | Medium (when sharded) | Per-tenant ops (point-in-time restore) are hard |

Selection guidelines:
- Regulatory/contractual physical isolation, per-tenant restore/migration, or per-tenant schema customization → DB-per-tenant
- Many small tenants → Shared DB (default)
- Mixed tiers (free tier shared, enterprise dedicated) → Hybrid: include `tenant_id` in every database's schema so tenants can be migrated cleanly between tiers

## 2. Shared-DB Design (`tenant_id`)
- Add `tenant_id NOT NULL` to every tenant-owned table and place it **first in the primary key** (Azure's guide also places the tenant identifier first to enable shard movement).
- Include `tenant_id` in child-table FKs so the database rejects cross-tenant references:
```sql
CREATE TABLE app.customers (
    tenant_id bigint NOT NULL REFERENCES app.tenants (id),
    id        bigint GENERATED ALWAYS AS IDENTITY,
    name      text   NOT NULL,
    PRIMARY KEY (tenant_id, id)
);
CREATE TABLE app.invoices (
    tenant_id   bigint NOT NULL,
    id          bigint GENERATED ALWAYS AS IDENTITY,
    customer_id bigint NOT NULL,
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES app.customers (tenant_id, id) ON DELETE RESTRICT
);
```
  Even though `id` alone is unique, a composite PK enables composite FKs and aligns tenant-scoped access with the index. Use the same pattern with UUIDv7 IDs.
- Scope uniqueness per tenant: `UNIQUE (tenant_id, email)`, `UNIQUE (tenant_id, number)`.
- Keep shared cross-tenant reference data (country codes, currencies) in tables without `tenant_id`, granting the application only `SELECT`.
- Enforcing isolation: use RLS on PostgreSQL and SQL Server (see section 4 of [security.md](security.md)). MySQL lacks RLS—enforce a repository-layer convention requiring `tenant_id` on every query and back it with automated tests.
- Design tenant deletion and data export procedures upfront (every tenant table must be reachable by `tenant_id`).

## 3. History and Auditing
| Requirement | Approach |
|---|---|
| Query historical row state as of a point in time (SQL Server / Azure SQL) | System-versioned temporal table (requires PK, `PERIOD FOR SYSTEM_TIME` with two `datetime2` columns; history table must match column count, names, order, and types; BLOB columns incur high storage cost) |
| Same (PostgreSQL) | No built-in system-versioning. Use triggers writing to a `<table>_history` table, or the `temporal_tables` extension |
| Track validity periods (contract terms, price effective dates) | Range types (`tstzrange`) + `EXCLUDE` to prevent overlaps. PostgreSQL 18 supports `PRIMARY KEY (id, valid_during WITHOUT OVERLAPS)` and `PERIOD` FKs |
| Track who changed what and when (business audit) | Append-only audit table |
| Audit DB-level operations | `pgAudit` (section 7 of [security.md](security.md)) |

Audit table template:
```sql
CREATE TABLE app.audit_events (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id    bigint      NOT NULL,
    occurred_at  timestamptz NOT NULL DEFAULT now(),
    actor_id     bigint,                         -- NULL = system process
    action       text        NOT NULL CHECK (action IN ('insert', 'update', 'delete')),
    entity       text        NOT NULL,           -- e.g. 'invoices'
    entity_id    text        NOT NULL,           -- No FK (audit record must survive deletion of the target row)
    before_data  jsonb,
    after_data   jsonb
);
CREATE INDEX audit_events_entity_idx ON app.audit_events (tenant_id, entity, entity_id, occurred_at);
REVOKE UPDATE, DELETE, TRUNCATE ON app.audit_events FROM app_rw;
```
- Audit tables grow large: plan declarative partitioning by `occurred_at` and a retention policy.
- `before_data` and `after_data` contain PII; define retention and read privileges accordingly.
- Pairing hard deletes on main tables with an audit table replaces most use cases for soft delete (section 3 of [antipatterns.md](antipatterns.md)).

## 4. Standard Columns
```sql
created_at  timestamptz NOT NULL DEFAULT now(),
updated_at  timestamptz NOT NULL DEFAULT now()   -- maintained by trigger or ORM
```
```sql
CREATE FUNCTION app.set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER invoices_set_updated_at BEFORE UPDATE ON app.invoices
  FOR EACH ROW EXECUTE FUNCTION app.set_updated_at();
```
- Include `created_by` / `updated_by` only if required by auditing; if an audit table exists, you usually do not need them on the main table.
- If optimistic locking is needed, add `lock_version integer NOT NULL DEFAULT 0` and guard updates with `WHERE lock_version = :v`.

Sources: https://learn.microsoft.com/en-us/azure/azure-sql/database/saas-tenancy-app-design-patterns,
https://learn.microsoft.com/en-us/sql/relational-databases/tables/temporal-table-considerations-and-limitations,
https://www.postgresql.org/docs/current/ddl-constraints.html (composite FKs), https://www.postgresql.org/docs/18/release-18.html (`WITHOUT OVERLAPS` / `PERIOD`),
https://wiki.postgresql.org/wiki/Don't_Do_This (note on `temporal_tables`)
