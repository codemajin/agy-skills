# Chapter 4: Effective Indexing

## Contents
- Item 19 Sargability / 20 Composite index column order / 21 `INCLUDE` / 22 Partial indexes / 23 Leading-wildcard `LIKE` / 24 `OR` & `IN` / 25 Index maintenance cost
- How to format index proposals

Propose indexes from the query side; defer production creation procedures (`CREATE INDEX CONCURRENTLY`, `lock_timeout`, MySQL online DDL) to `effective-rdb`'s `migrations.md`.

## Item 19: Do Not Wrap Indexed Columns in Functions or Expressions
- **Rule**: In `WHERE`, `JOIN`, and `ORDER BY`, avoid wrapping indexed columns in functions or arithmetic. Transform the literal/parameter side into a range, or create a matching expression index.
- **Why**: `date(created_at) = ...` cannot use a plain B-tree index on `created_at` because the function's output order is not guaranteed to match the column's order.
```sql
-- Bad
WHERE date(created_at) = '2026-11-12'
WHERE extract(year FROM created_at) = 2026
WHERE lower(email) = lower($1)
WHERE price * 1.1 > 1000
WHERE coalesce(deleted_at, 'infinity') > now()
-- Good: rewrite as a range
WHERE created_at >= '2026-11-12' AND created_at < '2026-11-13'
WHERE price > 1000 / 1.1
-- Good: expression index when normalization is intrinsic
CREATE INDEX users_lower_email_idx ON users (lower(email));
WHERE lower(email) = lower($1)
```
- **Verified (MySQL 8.4.13)**: `DATE(created_at) < ...` produced `type=index` (full index scan, `possible_keys=NULL`), whereas `created_at < ...` produced `type=range`.
- **Dialects**: Expression indexes are supported in PostgreSQL, SQLite (3.9+), and MySQL 8.0.13+ functional key parts (`INDEX ((lower(email)))`). SQL Server indexes computed columns. The query expression must match the indexed expression exactly.
- For index-only scans on an expression index, also `INCLUDE` the base column (`CREATE INDEX ON tab (f(x)) INCLUDE (x)`).
- Sources: *Effective SQL* Item 28, https://www.postgresql.org/docs/18/indexes-index-only-scans.html

## Item 20: Order Composite Indexes: Equality → Range → Sort
- **Rule**: Order composite index columns as: (1) equality predicates first, then (2) one range predicate. To satisfy sorting via the index, place `ORDER BY` columns after equality columns.
- **Why**: B-tree indexes are searched from the leftmost prefix. "Rule of thumb: index for equality first—then for ranges." Columns to the right of a range predicate act only as filter predicates and do not narrow the scanned leaf range.
```sql
-- Query
SELECT id, total FROM orders
WHERE tenant_id = $1 AND status = 'open' AND created_at >= $2
ORDER BY created_at DESC LIMIT 50;
-- Good: two equality columns -> column serving both range and sort
CREATE INDEX orders_tenant_status_created_idx ON orders (tenant_id, status, created_at DESC);
-- Bad: range column first; tenant_id and status degrade to filter predicates
CREATE INDEX orders_created_tenant_idx ON orders (created_at, tenant_id, status);
```
- **Redundancy**: If both `(a)` and `(a, b)` exist, `(a)` is usually redundant (SQLite's query planner docs also recommend dropping prefix-redundant indexes). Never drop a `UNIQUE` index.
- **PG18 skip scan**: PostgreSQL 18 can use a composite B-tree index even without an equality predicate on the leading column when the leading column has low cardinality (`Index Searches > 1` in `EXPLAIN ANALYZE`). Treat this as a way to judge whether an existing index suffices—not as a replacement for proper column ordering.
- Sources: https://use-the-index-luke.com/sql/where-clause/the-equals-operator/concatenated-keys, https://use-the-index-luke.com/sql/where-clause/searching-for-ranges/greater-less-between-tuning-sql-access-filter-predicates, https://www.sqlite.org/queryplanner.html, https://www.postgresql.org/docs/18/release-18.html

## Item 21: Keep INCLUDE Covering Indexes Narrow
- **Rule**: When a hot query selects only a few narrow columns, add them via `INCLUDE (...)` to enable an index-only scan. Avoid wide columns or heavily updated tables.
- **Why**: Index-only scans require (1) a supporting index type (always true for B-tree), (2) all referenced columns present in the index, and (3) visibility-map bits set (`VACUUM`ed pages). "be conservative about adding non-key payload columns to an index, especially wide columns." On frequently modified tables, heap fetches negate the gain.
```sql
CREATE INDEX orders_customer_idx ON orders (customer_id) INCLUDE (status, total);
SELECT status, total FROM orders WHERE customer_id = $1;   -- Index Only Scan (check Heap Fetches)
```
- `INCLUDE` columns do not participate in uniqueness (`UNIQUE (x) INCLUDE (y)` enforces uniqueness on `x` only).
- **Dialects**: PostgreSQL (B-tree, GiST, SP-GiST) and SQL Server support `INCLUDE`. MySQL and SQLite do not—append extra columns as trailing key columns (remember InnoDB secondary indexes already contain the PK).
- Source: https://www.postgresql.org/docs/18/indexes-index-only-scans.html

## Item 22: Match Partial Index Predicates Literally in Queries
- **Rule**: Use partial indexes (`WHERE ...`) to index only a small hot subset of rows (e.g., pending jobs, active records). Write the exact same predicate literally in the query's `WHERE` clause.
- **Why**: The planner uses a partial index only when it can prove the query's `WHERE` implies the index predicate (it does not run a general theorem prover). "parameterized query clauses do not work with a partial index" (`status = $1` does not imply `status = 'pending'`).
```sql
CREATE INDEX jobs_pending_idx ON jobs (run_at) WHERE status = 'pending';
-- Good: literal match
SELECT id FROM jobs WHERE status = 'pending' AND run_at <= now() ORDER BY run_at LIMIT 10;
-- Bad: parameterized predicate cannot match the partial index
SELECT id FROM jobs WHERE status = $1 AND run_at <= now();
```
- Do not create one partial index per enum value ("This is a bad idea!")—use a single composite index or partitioning instead.
- **Dialects**: PostgreSQL, SQLite (3.8+), and SQL Server (filtered indexes, with the same parameterization caveat). Not supported in MySQL.
- Source: https://www.postgresql.org/docs/18/indexes-partial.html

## Item 23: Use pg_trgm or Full-Text Search for Leading-Wildcard LIKE
- **Rule**: Prefix `LIKE 'abc%'` can use a B-tree index (in PostgreSQL with non-`C` collation, add a `text_pattern_ops` index). For `LIKE '%abc%'` or `ILIKE`, use a `pg_trgm` GIN index or full-text search.
```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX products_name_trgm_idx ON products USING gin (name gin_trgm_ops);
SELECT id, name FROM products WHERE name ILIKE '%' || $1 || '%';   -- escape wildcards in $1 (Item 49)
```
- **Why**: A leading `%` prevents left-to-right B-tree traversal. `pg_trgm` handles unanchored patterns, but very short patterns (1–2 chars) yield no trigrams and degrade to a full index scan—enforce a minimum query length. Use GIN for filtering and GiST for similarity nearest-neighbor sorting (`ORDER BY name <-> $1 LIMIT 10`).
- When linguistic tokenization or relevance ranking is required, use full-text search (PostgreSQL `tsvector`, MySQL `FULLTEXT`, SQLite `FTS5`) or a dedicated search engine.
- Sources: https://www.postgresql.org/docs/18/pgtrgm.html, https://www.postgresql.org/docs/18/indexes-opclass.html (`text_pattern_ops`)

## Item 24: Ensure Each OR Branch Is Indexed or Use UNION ALL; Use = ANY for IN Lists
- **Rule**: For `OR` across different columns, verify every branch has a usable index; otherwise split into `UNION ALL` (or `UNION`, or exclude the first branch's condition in the second branch to prevent duplicates). For `OR` on the same column, use `IN` or `= ANY`.
- **Why**: Per SQLite docs, if even one `OR` branch lacks an index, the query falls back to a full table scan. PostgreSQL can combine branches with BitmapOr, but still needs an index per branch. PG18 converts same-column `OR`s to arrays and `IN (VALUES ...)` to `= ANY`; PG17 improved B-tree `IN`-list search efficiency.
```sql
-- Different columns (assuming indexes on email and phone)
SELECT id FROM users WHERE email = $1
UNION ALL
SELECT id FROM users WHERE phone = $2 AND email IS DISTINCT FROM $1;
-- Same column
SELECT id FROM orders WHERE status = ANY($1::text[]);   -- PG
```
- Sources: https://www.sqlite.org/queryplanner.html, https://www.postgresql.org/docs/18/release-18.html, https://www.postgresql.org/docs/17/release-17.html

## Item 25: Remove Unused and Redundant Indexes
- **Rule**: Before adding a new index, check whether reordering or extending an existing index is enough. Periodically identify and propose dropping unused indexes (perform actual drops via `effective-rdb` procedures).
- **Why**: Every index slows down `INSERT`/`UPDATE`/`DELETE`, inhibits PostgreSQL HOT updates, and consumes RAM. *Use The Index, Luke*: tuning column order on one index beats piling on multiple indexes.
```sql
-- PG: wait a representative window after stats reset; note replica usage is tracked separately
SELECT s.relname, s.indexrelname, s.idx_scan, pg_size_pretty(pg_relation_size(s.indexrelid)) AS size
FROM pg_stat_user_indexes s
JOIN pg_index i ON i.indexrelid = s.indexrelid
WHERE s.idx_scan = 0 AND NOT i.indisunique
ORDER BY pg_relation_size(s.indexrelid) DESC;
```
- Never drop indexes backing `UNIQUE` constraints, primary keys, or foreign keys just because `idx_scan = 0`.
- **Dialects**: MySQL offers `sys.schema_unused_indexes` and invisible indexes (`ALTER TABLE ... ALTER INDEX ... INVISIBLE`) to test before dropping. SQL Server provides `sys.dm_db_index_usage_stats`.
- Source: https://use-the-index-luke.com/sql/where-clause/the-equals-operator/concatenated-keys

## How to Format Index Proposals
Include all six items when proposing an index:
1. Target query (which `WHERE` / `ORDER BY` clauses it serves)
2. Index DDL (with column-order rationale: equality → range → sort)
3. Overlap with existing indexes (replace vs. add)
4. Write overhead (whether the table is write-heavy)
5. Verification steps: before/after `EXPLAIN (ANALYZE, BUFFERS)` on local or staging
6. Note deferring production creation (`CREATE INDEX CONCURRENTLY`, etc.) to `effective-rdb`
