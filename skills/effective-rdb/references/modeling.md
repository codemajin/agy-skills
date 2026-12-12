# Modeling: Normalization, Naming, and Relationships

## Contents
1. Default Normalization
2. Conditions for Denormalizing
3. Distinguishing Snapshots from Denormalization
4. Representing Relationships
5. Naming Conventions
6. Documentation

## 1. Default Normalization
- Target 3NF as the baseline: every non-key attribute depends only on the primary key, with no transitive dependencies between non-key attributes.
- Diagnostic questions:
  - Is the same fact (customer address, product name) stored in two or more places? → Replace one with a foreign key reference.
  - Does a column's value depend on another non-key column (e.g., `zip_code` → `prefecture`)? → Extract to a separate table.
  - Does a single column hold multiple values (comma-separated strings, arrays of foreign IDs)? → Extract to a dependent or junction table.
- Normalization prevents update anomalies (updating only one copy of the same fact) structurally.

## 2. Conditions for Denormalizing
Denormalize only when all three conditions are met, and record the rationale in `COMMENT ON` or design notes:
1. A measured performance problem exists (`EXPLAIN ANALYZE`, slow query logs) and cannot be solved with indexing or query rewrites.
2. A synchronization mechanism keeps duplicated values consistent:
   - Computable from columns in the same row → generated column (PG18 defaults to `VIRTUAL`; use `STORED` if indexing is required)
   - Aggregation or join result → materialized view (`REFRESH MATERIALIZED VIEW CONCURRENTLY` requires a `UNIQUE` index)
   - Copy of another table's values → trigger (with tests) or reconciliation batch job
3. The source of truth and drift-handling policy are explicitly defined.

## 3. Distinguishing Snapshots from Denormalization
Capturing a point-in-time value is a business requirement, not denormalization:
```sql
CREATE TABLE order_items (
    order_id    bigint  NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    line_no     integer NOT NULL CHECK (line_no > 0),
    product_id  bigint  NOT NULL REFERENCES products (id),
    unit_price  numeric(19,4) NOT NULL CHECK (unit_price >= 0), -- unit price at order time (preserved even if products.price changes later)
    quantity    integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (order_id, line_no)
);
```
Billing addresses, tax rates, and exchange rates follow the same rule.

## 4. Representing Relationships
| Relationship | Representation |
|---|---|
| 1:N | FK column on the child (`NOT NULL`, or nullable with a documented reason if optional) |
| 1:1 | `UNIQUE` on the child's FK (or share the parent's PK as the child's PK). Useful for optional attribute groups or isolating PII |
| N:M | Junction table with composite PK `(a_id, b_id)` plus an index on `(b_id)` for reverse lookups |
| Hierarchy | Adjacency list (`parent_id` FK) + recursive CTE by default. For frequent deep reads, use a closure table `(ancestor, descendant, depth)` |
| Subtypes (type-specific columns) | Shared parent table + per-subtype child tables (child PK = FK to parent PK). If few subtype columns exist, a single table + `CHECK` can suffice |
| Referencing multiple parent types | Use the alternatives to Polymorphic Associations in [antipatterns.md](antipatterns.md) |

## 5. Naming Conventions
Follow existing project conventions when present (renaming is a breaking change). Otherwise:
- Lowercase `snake_case`. PostgreSQL folds unquoted identifiers to lowercase, so mixed-case names cause "does not exist" errors depending on quoting (PG wiki).
- Be consistent with singular or plural table names (matching your ORM's default is easiest).
- Primary key `id`; FKs `<referenced_singular>_id`; booleans `is_` / `has_`; timestamps `_at` (`timestamptz`); dates `_on` or `_date`.
- Include units in column names (`amount_jpy` or a paired currency column instead of bare `amount`; `timeout_ms`).
- Name constraints and indexes consistently: `<table>_<cols>_key` (`UNIQUE`), `<table>_<cols>_fkey`, `<table>_<col>_check`, `<table>_<cols>_idx` (matching PostgreSQL's automatic naming).
- Avoid SQL reserved words (`user`, `order`, `group`) as table names. Do not use names starting with `pg_` in PostgreSQL.
- Do not mix overlapping flags and statuses (e.g., `is_active` alongside `status = 'inactive'` invites contradictions).

## 6. Documentation
- Maintain an ER diagram (Mermaid `erDiagram` is sufficient) and a one-line purpose for each table.
- Document column semantics, units, and `NULL` meanings using `COMMENT ON COLUMN`:
```sql
COMMENT ON COLUMN invoices.due_on IS 'Payment due date (calendar date in the customer timezone)';
```

Sources: https://wiki.postgresql.org/wiki/Don't_Do_This, https://www.postgresql.org/docs/18/release-18.html (generated columns),
https://www.postgresql.org/docs/current/ddl-schemas.html (`pg_` prefix)
