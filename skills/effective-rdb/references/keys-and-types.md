# Keys and Data Types

## Contents
1. Choosing a Primary Key
2. Using UUIDs
3. Type Quick Reference (Semantics → DBMS)
4. Representing Statuses and Categories
5. JSON Columns
6. DBMS Differences Table

## 1. Choosing a Primary Key
| Scenario | First Choice |
|---|---|
| Single DB, IDs not exposed externally | `bigint GENERATED ALWAYS AS IDENTITY` (PG), `BIGINT UNSIGNED AUTO_INCREMENT` (MySQL), `INTEGER PRIMARY KEY` (SQLite) |
| IDs exposed in URLs/APIs, distributed generation, or DB merges/migrations | UUIDv7 |
| Junction table | Composite primary key of both FKs |
| Shared-DB multitenancy | Composite primary key `(tenant_id, id)` ([multitenancy-and-history.md](multitenancy-and-history.md)) |

- In new PostgreSQL designs, use identity columns rather than `serial` (`serial` is syntactic sugar for a sequence and complicates dependency and privilege management; PG wiki).
  `GENERATED ALWAYS` rejects accidental manual inserts; use `OVERRIDING SYSTEM VALUE` during data migrations.
- Default to `bigint` because 32-bit `int` can be exhausted.
- Sequences and `AUTO_INCREMENT` produce gaps (e.g., on rollback). If gapless sequential numbers (such as invoice numbers) are legally required, use a separate mechanism such as a counter table with row locking.
- Protect natural keys (email, SKU, external system ID) with `UNIQUE` constraints in addition to the surrogate key; a surrogate key alone does not prevent duplicates.
- In MySQL InnoDB, the primary key is the clustered index and is appended to every secondary index. Keep the PK short and monotonically increasing (MySQL 8.4 manual).

## 2. Using UUIDs
- RFC 9562 (May 2024) recommends UUIDv7 for new systems (§5.7) and storing UUIDs as 128-bit binary values in databases (§6.13). Because v7 is time-ordered, it maintains index locality and avoids the page splits caused by random v4 UUIDs.
- RFC 9562 §8: Do not treat UUIDs as unguessable capabilities granting access on possession. UUIDv7 exposes creation timestamps (a minor attack surface by design). If secrecy is needed, use a separate random token for external exposure.
- Do not use name-based UUIDs (v3/v5) as primary keys because the underlying input values can change.

```sql
-- PostgreSQL 18+
CREATE TABLE documents (
    id          uuid PRIMARY KEY DEFAULT uuidv7(),
    created_at  timestamptz NOT NULL DEFAULT now()
);
-- PostgreSQL 17 and earlier: no built-in uuidv7(). Generate v7 in the application or use an extension. gen_random_uuid() is v4.
```
```sql
-- MySQL: BINARY(16). MySQL's UUID() is v1, so generate v7 in the application and pass it in.
CREATE TABLE documents (
    id          BINARY(16) NOT NULL PRIMARY KEY,
    created_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- Insert: UUID_TO_BIN('<v7 string>')  -- Do NOT pass swap_flag=1; that is for v1, not v7
-- Read:   BIN_TO_UUID(id)
```

## 3. Type Quick Reference (Semantics → DBMS)
| Semantics | PostgreSQL | MySQL 8.4 / 9.7 | SQLite (`STRICT`) | Avoid |
|---|---|---|---|---|
| Event timestamp | `timestamptz` | `DATETIME(6)` (UTC convention); `TIMESTAMP` stops at 2038-01-19 | `TEXT` (ISO 8601 UTC) or `INTEGER` (Unix epoch) | PG `timestamp`, `timetz`, `timestamp(0)` (rounding can push times into the future) |
| Calendar date | `date` | `DATE` | `TEXT` (`YYYY-MM-DD`) | Storing `00:00` in a timestamp column as a date |
| Money | `numeric(19,4)` + currency code `text CHECK (currency ~ '^[A-Z]{3}$')` (ISO 4217; apply currency-specific decimals like JPY 0-digit at issuance/display) | `DECIMAL(19,4)` | `INTEGER` (minor units) | `money`, `float`/`double`/`real` |
| String | `text` + `CHECK (char_length(x) <= n)` if length is a business rule | `VARCHAR(n)` (meaningful `n` since it affects index key length and row size), `utf8mb4` | `TEXT` | PG `char(n)`, arbitrary `varchar(255)`, MySQL `utf8`/`utf8mb3` |
| Boolean | `boolean` | `BOOLEAN` (`TINYINT(1)`) | `INTEGER` + `CHECK (x IN (0,1))` | `'Y'`/`'N'` strings |
| Ratio / decimal measurement | `numeric` or `double precision` (if approximation is acceptable) | `DECIMAL` / `DOUBLE` | `REAL` | — |
| Time period / range | `tstzrange` / `daterange` (prevent overlaps with `EXCLUDE` or PG18 `WITHOUT OVERLAPS`) | Start + end columns + `CHECK` | Start + end columns + `CHECK` | Closed-interval `BETWEEN` (use `>= AND <`) |
| IP address | `inet` / `cidr` | `VARBINARY(16)` | `TEXT` | — |
| Semi-structured metadata | `jsonb` | `JSON` | `TEXT` + `json_valid` `CHECK` | PG `json` |

- For timezone-less wall-clock times (e.g., "every day at 09:00"), pair `time` or `timestamp` with an IANA timezone name column (`Asia/Tokyo`). Never use fixed offsets like `+09:00` as timezone names (PostgreSQL interprets POSIX offsets with the inverted sign).
- Always use `utf8mb4` on MySQL tables. `utf8mb3` is deprecated and slated for removal after 8.0/8.4 LTS.
- SQLite defaults to type affinity; always declare new tables with `STRICT` (SQLite 3.37.0+).

## 4. Representing Statuses and Categories
| Approach | Add Value | Remove / Rename | Attributes (label, sort order, deprecated) | When to Use |
|---|---|---|---|---|
| Lookup table + FK | `INSERT` | `UPDATE`/`DELETE` (protected by FK) | Supported | Default. Values change with business rules, or labels/translations are needed |
| `CHECK (status IN (...))` | `DROP` + `ADD` constraint (PG: `NOT VALID` → `VALIDATE`) | Same | Not supported | Small, stable set that changes only with code deployments |
| PostgreSQL `enum` | `ALTER TYPE ... ADD VALUE` (transactional since PG12) | Cannot remove or reorder (requires recreating type) | Not supported | Confirmed append-only set |
| MySQL `ENUM` | `ALTER TABLE` (non-tail changes may rebuild table) | Same | Not supported | Generally avoid; use lookup table or `CHECK` |

```sql
CREATE TABLE invoice_statuses (
    code        text PRIMARY KEY,           -- 'draft', 'issued', 'paid', 'void'
    label       text NOT NULL,
    sort_order  integer NOT NULL,
    is_terminal boolean NOT NULL DEFAULT false
);
-- invoices.status text NOT NULL REFERENCES invoice_statuses (code)
```

Generated columns (PostgreSQL 18): default is `VIRTUAL` (computed on read, zero storage). Use `STORED` when you need an index, logical replication, or expensive computation caching. Both can reference only columns of the same row and immutable functions.

## 5. JSON Columns
- Any attribute used for filtering, joins, aggregation, or constraints should be a regular column. Reserve JSON for externally structured payloads (raw webhooks) or opaque configuration blobs not interpreted by the DB.
- Use `jsonb` in PostgreSQL (use `json` only when key order or duplicate keys must be preserved). Keep documents reasonably structured and small (updates lock the entire row).
- Indexes: default `GIN (doc)` if you need key-existence (`?`) queries; `GIN (doc jsonb_path_ops)` for containment (`@>`) workloads (smaller and faster); expression index `((doc->>'type'))` when querying a single key.
- Enforce minimal structure with `CHECK (jsonb_typeof(payload) = 'object')`.

## 6. DBMS Differences Table
| Topic | PostgreSQL 18 | MySQL 8.4 / 9.7 (InnoDB) | SQLite 3.37+ | SQL Server |
|---|---|---|---|---|
| Auto-increment | Identity (`serial` deprecated) | `AUTO_INCREMENT` | `INTEGER PRIMARY KEY` | `IDENTITY` |
| `CHECK` | Enforced | Enforced since 8.0.16 (ignored earlier) | Enforced | Enforced |
| Foreign keys | Enforced; child index manual | Enforced; auto-creates index if missing | **Disabled by default**; `PRAGMA foreign_keys = ON;` per connection | Enforced; child index manual |
| Partial indexes | Supported | Not supported (workaround via generated column) | Supported | Filtered indexes |
| Type strictness | Strict | Depends on `sql_mode` (enable `STRICT_TRANS_TABLES`) | Type affinity by default; `STRICT` enforces types | Strict |
| Transactional DDL | Rollback supported (except `CONCURRENTLY`) | Implicit commit (failures leave partial changes) | Rollback supported | Mostly supported |
| RLS | Supported | Not supported (views / app) | Not supported | Supported |
| Timestamps | `timestamptz` | `DATETIME` / `TIMESTAMP` (2038 limit) | `TEXT` / `INTEGER` | `datetime2` / `datetimeoffset` |

- MySQL 9.7 is an LTS release (GA April 2026); MySQL 8.0 extended support ended April 30, 2026. The design guidance here applies identically to 8.4 and 9.7.
- Oracle is outside this skill's differences table; apply general principles and verify types against the official Oracle manual.
- Entries for MySQL FK indexing, `sql_mode`, and SQL Server DDL reflect general documentation; verify against the respective manual for critical decisions.

Sources: https://wiki.postgresql.org/wiki/Don't_Do_This, https://www.postgresql.org/docs/18/release-18.html, https://www.rfc-editor.org/rfc/rfc9562.html,
https://www.postgresql.org/docs/current/datatype-json.html, https://dev.mysql.com/doc/refman/8.4/en/innodb-index-types.html,
https://dev.mysql.com/doc/refman/8.4/en/datetime.html, https://dev.mysql.com/doc/refman/8.4/en/charset-unicode-utf8mb3.html,
https://dev.mysql.com/doc/refman/8.4/en/create-table-check-constraints.html, https://sqlite.org/foreignkeys.html, https://sqlite.org/stricttables.html,
https://www.cybertec-postgresql.com/en/lookup-table-or-enum-type/
