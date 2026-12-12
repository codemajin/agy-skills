# Antipatterns and Alternatives

## Contents
1. Quick Reference (Detection Clues → Alternatives)
2. Replacement DDL
3. Soft Delete
4. PostgreSQL-Specific Deprecations

## 1. Quick Reference
Chapter names follow Bill Karwin, *SQL Antipatterns, Volume 1* (Pragmatic, 2022).

| Name | Detection Clues | Why It Hurts | Alternative |
|---|---|---|---|
| Jaywalking | Comma-separated `tags text`, `user_ids` column, arrays holding foreign IDs | Cannot enforce FK, indexes cannot help lookups, length and delimiter bugs | Junction table |
| Multicolumn Attributes | `tag1, tag2, tag3`, `phone1, phone2` | Fixed upper limit, searches require `OR` | Dependent table |
| Entity-Attribute-Value (EAV) | `(entity_id, attr_name, attr_value text)` | Cannot enforce types, `NOT NULL`, or FKs; reconstructing rows requires heavy joins | Normalize into columns, subtype tables, or `jsonb` for semi-structured data |
| Polymorphic Associations | `commentable_type` + `commentable_id`, `owner_type`/`owner_id` | Cannot declare FKs; produces orphan rows | Per-parent junction tables, shared parent table, or exclusive FKs + `CHECK` |
| Keyless Entry | `*_id` column with no FK | Orphan rows and broken referential integrity | Add FK (for existing data: `NOT VALID` → clean up → `VALIDATE`) |
| ID Required | Junction table has only surrogate `id` with no `UNIQUE (a_id, b_id)` | Duplicate rows | Composite PK or `UNIQUE` |
| Naive Trees | Only `parent_id` for deep, frequently traversed hierarchies | Self-join per level of depth | Recursive CTE, closure table, or path enumeration (`ltree`) |
| Metadata Tribbles | `sales_2024`, `sales_2025`, `amount_2024` columns | Yearly DDL churn; complex cross-period aggregation | Single table (+ declarative partitioning) |
| Rounding Errors | Monetary values stored as `FLOAT`/`DOUBLE`/`REAL` | Binary floating-point rounding errors | `numeric` / `DECIMAL`, or integer minor units |
| 31 Flavors | Volatile business values hardcoded in `ENUM` or `CHECK` | Requires DDL whenever values are added or removed | Lookup table |
| Phantom Files | Storing only file paths in DB without coordinating deletion/backup | Orphan files or broken references | Object storage + key and metadata (size, hash) in DB with a defined deletion workflow |
| Index Shotgun | No indexes at all, or indexes on every column | Slow reads / slow writes | See section 6 of [constraints.md](constraints.md) |
| Readable Passwords | Plaintext or reversibly encrypted `password` column | Full password exposure on breach | Application-side password hashing such as Argon2id (see `secure-coding` skill) |

## 2. Replacement DDL

### Junction Table (Alternative to Jaywalking)
```sql
CREATE TABLE article_tags (
    article_id bigint NOT NULL REFERENCES articles (id) ON DELETE CASCADE,
    tag_id     bigint NOT NULL REFERENCES tags (id)     ON DELETE CASCADE,
    PRIMARY KEY (article_id, tag_id)
);
CREATE INDEX article_tags_tag_id_idx ON article_tags (tag_id);
```

### Alternatives to Polymorphic Associations
When comments can belong to either articles or products:
```sql
-- (a) Shared parent table: both articles and products reference commentables
CREATE TABLE commentables (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY);
CREATE TABLE articles (id bigint PRIMARY KEY REFERENCES commentables (id), ...);
CREATE TABLE products (id bigint PRIMARY KEY REFERENCES commentables (id), ...);
CREATE TABLE comments (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    commentable_id bigint NOT NULL REFERENCES commentables (id) ON DELETE CASCADE,
    body           text   NOT NULL
);

-- (b) Exclusive multiple FKs: when parent types are few and unlikely to grow
CREATE TABLE comments (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    article_id bigint REFERENCES articles (id) ON DELETE CASCADE,
    product_id bigint REFERENCES products (id) ON DELETE CASCADE,
    body       text   NOT NULL,
    CONSTRAINT comments_one_parent CHECK (num_nonnulls(article_id, product_id) = 1)  -- MySQL/SQLite: (article_id IS NOT NULL) + (product_id IS NOT NULL) = 1
);
-- MySQL: ON DELETE CASCADE / RESTRICT works with CHECK. ON DELETE SET NULL raises ERROR 3823 (cannot combine CHECK with referential action that modifies the column)
-- (c) Per-parent junction tables: article_comments(article_id, comment_id), product_comments(...)
```
If an ORM (Rails `polymorphic`, Django `GenericForeignKey`) already uses this pattern in an existing codebase, present the migration cost alongside the alternatives and recommend using the alternatives for new tables.

### Alternatives to EAV
- Attributes known at design time → regular columns
- Attributes vary by subtype → shared base table + subtype-specific tables (see Subtypes in [modeling.md](modeling.md))
- User-defined custom fields with light querying → `jsonb` column + expression indexes on needed keys; store field definitions (name, type) in a separate metadata table and validate in the application

## 3. Soft Delete
Do not use soft delete as the default. Confirm the actual requirement first.

| Goal | Recommendation |
|---|---|
| Keep change/deletion history (auditing) | Hard delete the main table; record changes in an append-only audit table ([multitenancy-and-history.md](multitenancy-and-history.md)) |
| Undo accidental deletions within a window | Soft delete + scheduled job to hard delete after the retention period |
| Keep deleted rows referenced by FKs (e.g., products on past orders) | Soft delete ("deprecated/archived" status) or store snapshots on the referencing side |
| Legal retention | Move to an archive table with defined retention and purge procedures |

Mandatory companion measures whenever soft delete is chosen:
- Enforce uniqueness with a partial `UNIQUE` index (`WHERE deleted_at IS NULL`); otherwise deleted rows block re-registration.
  - MySQL lacks partial indexes. A workaround is a generated column `active_email VARCHAR(255) AS (IF(deleted_at IS NULL, email, NULL)) STORED` with a `UNIQUE` constraint (leveraging that `NULL` values do not collide; verified on MySQL 8.4 to allow duplicate deleted emails while rejecting duplicate active emails). Explicitly document this as a workaround.
- Add partial indexes for active-row queries.
- Prevent accidental reads of deleted rows: default view (`CREATE VIEW active_users AS ... WHERE deleted_at IS NULL`), ORM default scope, or RLS policy. Forgetting a `WHERE` filter leaks deleted data (a privacy issue).
- Define a retention period and a hard-delete purge job (tables do not shrink on their own).
- Remember that FK `ON DELETE` actions do not fire on soft deletes; explicitly design child-row handling.
- Soft delete does not satisfy PII erasure requests.

## 4. PostgreSQL-Specific Deprecations ("Don't Do This" Wiki)
| Avoid | Use Instead |
|---|---|
| Rules | Triggers |
| Table inheritance | Foreign keys, declarative partitioning |
| `NOT IN (subquery)` | `NOT EXISTS` (`NOT IN` returns 0 rows if the subquery yields any `NULL`) |
| Uppercase identifiers | Lowercase `snake_case` |
| `BETWEEN` for timestamps | `>= AND <` |
| `timestamp`, `timetz`, `timestamp(0)`, `CURRENT_TIME` | `timestamptz`, `now()` |
| `char(n)`, default `varchar(n)` | `text` + `CHECK` |
| `money` | `numeric` |
| `serial` | `GENERATED ... AS IDENTITY` |
| `SQL_ASCII` encoding | `UTF8` |
| TCP `trust` authentication | `scram-sha-256` |

Sources: https://pragprog.com/titles/bksap1/sql-antipatterns-volume-1/ (chapter taxonomy), https://wiki.postgresql.org/wiki/Don't_Do_This,
https://dev.to/halimsamy/sql-soft-deleting-and-unique-constraint-48k4 (MySQL workaround),
https://alivedise.github.io/backend-engineering-essentials/distributed-systems/soft-deletes-and-data-retention (soft deletes and retention)
