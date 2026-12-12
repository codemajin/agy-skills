# Chapter 6: Access Patterns

## Contents
- Item 32 N+1 / 33 Keyset pagination / 34 `COUNT(*)` / 35 Random rows / 36 Bulk inserts / 37 Connection pooling

## Item 32: Eliminate N+1 Queries
- **Rule**: Never query one row at a time inside a loop. Join the tables or fetch the set of keys in a single query.
```python
# Bad: 101 round-trips for 100 orders
orders = db.fetch("SELECT id, customer_id FROM orders WHERE created_at >= %s", (since,))
for o in orders:
    c = db.fetch_one("SELECT name FROM customers WHERE id = %s", (o.customer_id,))

# Good (PG): pass an array as a single parameter
ids = list({o.customer_id for o in orders})
customers = db.fetch("SELECT id, name FROM customers WHERE id = ANY(%s)", (ids,))
```
```sql
-- Good: just join
SELECT o.id, c.name FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.created_at >= $1;
```
- **Why**: Even if each individual query is fast, network round-trips plus parse/plan overhead multiply by row count. These show up at the top of `pg_stat_statements` sorted by total execution time (Item 28).
- **ORMs**: Use eager loading (SQLAlchemy `selectinload` / `joinedload`, Django `select_related` / `prefetch_related`, Rails `includes` / `preload`, Prisma `include`). For one-to-many relationships where joins duplicate parent rows, prefer `IN`-based loading (`selectinload`, `prefetch_related`, `preload`).
- **Batch size**: PostgreSQL `= ANY($1)` uses one parameter regardless of array size. MySQL and SQLite `IN (?, ?, ...)` have placeholder limits (SQLite `SQLITE_MAX_VARIABLE_NUMBER` defaults to 999 before 3.32.0 and 32766 since 3.32.0; https://www.sqlite.org/limits.html), so chunk into batches of a few thousand. Ensure the lookup key is indexed.
- Sources: https://supabase.com/blog/postgres-best-practices-for-ai-agents (data access patterns), https://www.tigerdata.com/blog/why-giant-in-clauses-slow-down-your-app (vendor analysis)

## Item 33: Use Keyset Pagination; Limit OFFSET to Shallow Pages
- **Rule**: For deep pagination (infinite scroll, API cursors, batch scanning), use the seek method filtering by the last row of the previous page. Make `ORDER BY` unique (Item 11) and back it with a matching-order index.
- **Why**: "The rows skipped by an OFFSET clause still have to be computed inside the server." `OFFSET 100000` reads and discards 100,000 rows, and concurrent inserts/deletes shift pages, causing duplicates or skipped rows.
```sql
CREATE INDEX articles_pub_id_idx ON articles (published_at DESC, id DESC);
-- First page
SELECT id, title, published_at FROM articles ORDER BY published_at DESC, id DESC LIMIT 20;
-- Next page (pass published_at and id of the last row from the previous page)
SELECT id, title, published_at FROM articles
WHERE (published_at, id) < ($1, $2)
ORDER BY published_at DESC, id DESC
LIMIT 20;
```
```sql
-- MySQL (row-value comparisons use indexes poorly; verified on 8.4.13: row value used only status of (status, created_at) with key_len=82, whereas expanded form used range with key_len=95) and SQL Server (no row values): expand explicitly
WHERE published_at < ? OR (published_at = ? AND id < ?)
-- Adding a redundant leading bound helps turn published_at into an index access predicate
WHERE published_at <= ? AND (published_at < ? OR id < ?)
```
- **Trade-offs**: Cannot jump to arbitrary page numbers. To paginate backward, invert comparisons and sort direction, then reverse the result in the app. Expose cursors (`$1, $2`) as opaque tokens in APIs (see `web-api-design`).
- **When `OFFSET` is fine**: UIs where page numbers are meaningful, shallow pages (first few pages), or small tables.
- Sources: https://use-the-index-luke.com/sql/partial-results/fetch-next-page, https://use-the-index-luke.com/no-offset, https://www.postgresql.org/docs/18/queries-limit.html, https://dev.mysql.com/doc/refman/8.4/en/row-constructor-optimization.html, https://www.sqlite.org/rowvalue.html

## Item 34: Avoid Exact COUNT(*) on Every Page
- **Rule**: Do not run a full `COUNT(*)` on every list request. Detect whether a next page exists with `LIMIT n + 1`. If a total is required, cap the count (`SELECT count(*) FROM (SELECT 1 FROM t WHERE ... LIMIT 10001) s` to display "10,000+") or use estimated catalog statistics when an approximation suffices.
- **Why**: Counting scans all matching rows (under PostgreSQL MVCC, indexes alone often cannot answer without heap visibility checks). Keyset pagination loses its benefit if paired with a slow `COUNT(*)`.
```sql
-- Check for next page: fetch 21 rows; if row 21 exists, show "Next"
SELECT id, title FROM articles WHERE ... ORDER BY published_at DESC, id DESC LIMIT 21;
-- PG approximate total (whole table, as of last ANALYZE)
SELECT reltuples::bigint FROM pg_class WHERE oid = 'public.articles'::regclass;
```

## Item 35: Do Not Use ORDER BY random() on Large Tables
- **Rule**: Do not pick a random row by sorting the entire large table.
- **Why**: `ORDER BY random() LIMIT 1` assigns a random number to every row and sorts them all.
- **Alternatives**: In PostgreSQL, narrow candidates with `TABLESAMPLE SYSTEM (1)` before sorting (if slight bias is acceptable). If primary keys are dense, pick a random ID in range and fetch `WHERE id >= $1 ORDER BY id LIMIT 1` (biased toward rows immediately following gaps). Reserve `ORDER BY random()` for small tables where exact uniformity is required.
- Source: https://www.crunchydata.com/blog/simulating-update-or-delete-with-limit-in-postgres-ctes-to-the-rescue (cost of `random()` and `TABLESAMPLE`)

## Item 36: Bulk-Load with Multi-Row INSERT or COPY
- **Rule**: Never insert large volumes one row at a time. Use multi-row `VALUES` (hundreds to thousands of rows per batch), PostgreSQL `COPY ... FROM STDIN` (via driver copy API), or MySQL `LOAD DATA`.
- **Why**: Row-by-row inserts pay network, parse, and commit overhead on every row; under autocommit, every row triggers a WAL flush.
```sql
INSERT INTO events (user_id, kind, created_at) VALUES ($1, $2, $3), ($4, $5, $6), ...;   -- bind all values
```
- PostgreSQL 17+ supports `COPY ... (ON_ERROR ignore)` to skip malformed rows rather than aborting (default is `stop`); count and report skipped rows.
- For idempotent bulk loads, use `INSERT ... ON CONFLICT DO NOTHING` (Item 42).
- Source: https://www.postgresql.org/docs/17/release-17.html

## Item 37: Respect Connection-Pool Mode and Session State
- **Rule**: Behind a transaction-mode connection pooler such as PgBouncer, do not use features that rely on session-level state. Use `SET LOCAL` inside transactions for settings and `pg_advisory_xact_lock` for advisory locks.
- **Unsupported in PgBouncer transaction mode** ("Never" in `features.html`): `SET` / `RESET`, `LISTEN`, `WITH HOLD` cursors, SQL-level `PREPARE` / `DEALLOCATE`, session-level advisory locks, `PRESERVE` / `DELETE ROWS` temporary tables, and `LOAD`. Protocol-level prepared statements work when `max_prepared_statements` is non-zero. `ON COMMIT DROP` temporary tables also work.
- **Why**: The next transaction may run on a different backend connection, causing `SET search_path` or `SET statement_timeout` to leak to other clients or silently disappear.
```sql
BEGIN;
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SELECT pg_advisory_xact_lock(hashtext('nightly-report'));
-- ...
COMMIT;
```
- Source: https://www.pgbouncer.org/features.html
