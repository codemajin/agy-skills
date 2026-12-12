# Chapter 3: Readability

## Contents
- Item 13 `SELECT *` / 14 `JOIN` syntax / 15 CTEs / 16 Window functions & `LATERAL` / 17 `FILTER` / 18 Recursive CTEs

## Item 13: Avoid SELECT * in Production Code
- **Rule**: Explicitly list every column the application uses. Exceptions: `EXISTS (SELECT 1 ...)`, ad-hoc exploration, and temporary ORM expansions of `SELECT t.*`.
- **Why**: Adding or reordering columns breaks positional consumers; fetching unused wide columns (`text`, `jsonb`, `bytea`) wastes I/O and bandwidth; and `SELECT *` prevents index-only scans (Item 21).
```sql
-- Bad
SELECT * FROM orders WHERE customer_id = $1;
-- Good
SELECT id, status, total_amount, created_at FROM orders WHERE customer_id = $1;
```
- Source: https://www.postgresql.org/docs/18/indexes-index-only-scans.html (requires referencing only indexed columns)

## Item 14: Use Explicit JOIN Syntax and Qualify Columns
- **Rule**: Write joins with `JOIN ... ON` and qualify columns with table aliases (`o.id`). Avoid comma joins and unqualified column names.
- **Why**: Comma joins put join predicates in `WHERE`, where omitting one silently produces a Cartesian product. Unqualified columns turn ambiguous—or silently bind to the wrong table (especially dangerous in correlated subqueries)—when a joined table later gains a same-named column.
```sql
-- Bad
SELECT name, total FROM customers, orders WHERE customers.id = customer_id;
-- Good
SELECT c.name, o.total
FROM customers AS c
JOIN orders AS o ON o.customer_id = c.id;
```

## Item 15: Stage Complex Queries with CTEs
- **Rule**: Break long queries into meaningfully named CTEs (`WITH`). Because materialization affects performance, verify with `EXPLAIN`.
- **How it works (PG12+)**: Non-recursive, side-effect-free CTEs referenced once by the parent query are inlined and optimized together. CTEs referenced twice or more default to `MATERIALIZED` (creating an unindexed temporary copy).
  - `MATERIALIZED`: use when an expensive calculation should run once or when inlining produces a worse plan.
  - `NOT MATERIALIZED`: use when a CTE is referenced multiple times but each reference needs only a small slice (note the trade-off of repeated evaluation).
```sql
WITH recent AS NOT MATERIALIZED (
  SELECT id, customer_id, total FROM orders WHERE created_at >= now() - interval '30 days'
)
SELECT c.name, r.total
FROM recent r JOIN customers c ON c.id = r.customer_id
WHERE r.customer_id = $1;   -- inlining allows using the customer_id index
```
- **Dialects**: MySQL 8.0+, SQLite, and SQL Server support CTEs. `MATERIALIZED` hints exist in PostgreSQL and SQLite (3.35+); MySQL's optimizer decides automatically whether to merge derived tables and CTEs.
- For DML inside CTEs, see `data-changes.md` (Item 56).
- Source: https://www.postgresql.org/docs/18/queries-with.html

## Item 16: Prefer Window Functions and LATERAL Over Correlated Subqueries
- **Rule**: Use window functions or `LATERAL` for ranking, comparing adjacent rows, running/moving aggregates, and top-N per group.
- **Why**: Correlated subqueries in `SELECT` can re-execute for every outer row. Window functions compute in a single pass and express intent clearly.
```sql
-- Latest 1 order per customer (window function)
SELECT id, customer_id, created_at
FROM (
  SELECT o.id, o.customer_id, o.created_at,
         row_number() OVER (PARTITION BY o.customer_id ORDER BY o.created_at DESC, o.id DESC) AS rn
  FROM orders o
) t
WHERE rn = 1;

-- Latest 3 orders per customer (LATERAL: with index on orders (customer_id, created_at DESC), reads only 3 rows per customer)
SELECT c.id, o.id AS order_id, o.created_at
FROM customers c
CROSS JOIN LATERAL (
  SELECT o.id, o.created_at FROM orders o
  WHERE o.customer_id = c.id
  ORDER BY o.created_at DESC, o.id DESC
  LIMIT 3
) o;

-- Day-over-day delta
SELECT day, revenue,
       revenue - lag(revenue) OVER (ORDER BY day) AS diff
FROM daily_revenue;
```
- **Choosing**: Few parents with many children → `LATERAL` + index (avoids scanning all children). Full-table processing → window function. In PostgreSQL, `DISTINCT ON (customer_id) ... ORDER BY customer_id, created_at DESC` is also great for latest-1 per group.
- **Dialects**: `LATERAL` works in PostgreSQL and MySQL 8.0.14+; SQL Server uses `CROSS APPLY` / `OUTER APPLY`; SQLite lacks `LATERAL` (window functions since 3.25+). PG19 is slated to add `IGNORE NULLS` for window functions (as of RC).
- Sources: https://dev.mysql.com/doc/refman/8.4/en/lateral-derived-tables.html, *Effective SQL* Items 37–39

## Item 17: Use FILTER (or CASE) for Conditional Aggregation
- **Rule**: Compute per-condition counts and sums in a single table scan.
```sql
-- PG / SQLite 3.30+
SELECT count(*) FILTER (WHERE status = 'paid')     AS paid,
       count(*) FILTER (WHERE status = 'refunded') AS refunded,
       sum(total) FILTER (WHERE status = 'paid')   AS paid_amount
FROM orders WHERE created_at >= $1 AND created_at < $2;
-- MySQL / SQL Server
SELECT count(CASE WHEN status = 'paid' THEN 1 END)     AS paid,
       count(CASE WHEN status = 'refunded' THEN 1 END) AS refunded,
       sum(CASE WHEN status = 'paid' THEN total END)   AS paid_amount
FROM orders WHERE created_at >= ? AND created_at < ?;
```
- **Why**: Issuing separate queries per status or `UNION`ing scans the table repeatedly. `CASE` relies on implicit `ELSE NULL` being ignored by aggregates (writing `ELSE 0` breaks `count`).
- Source: https://modern-sql.com/feature/filter

## Item 18: Guard Recursive CTEs with CYCLE or Depth Limits
- **Rule**: Always protect recursive CTEs over potentially cyclic graphs (org charts, categories, dependencies) with cycle detection or a maximum depth.
```sql
-- PG14+ CYCLE clause
WITH RECURSIVE tree(id, parent_id, depth) AS (
  SELECT id, parent_id, 1 FROM categories WHERE id = $1
  UNION ALL
  SELECT c.id, c.parent_id, t.depth + 1
  FROM categories c JOIN tree t ON c.parent_id = t.id
  WHERE t.depth < 50                      -- depth cap (portable across all dialects)
) CYCLE id SET is_cycle USING path
SELECT id, depth FROM tree WHERE NOT is_cycle;
```
- **Why**: Corrupt cyclic data causes infinite recursion that exhausts memory and CPU until `statement_timeout` kills it.
- **Dialects**: `CYCLE` / `SEARCH` clauses are available in PostgreSQL 14+ (documented in PG18 docs). On other DBMSs, cap depth and track visited paths via string/array. SQL Server provides `OPTION (MAXRECURSION n)` (default 100).
- Source: https://www.postgresql.org/docs/18/queries-with.html
