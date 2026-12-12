# Chapter 2: Correct Results

## Contents
- Item 4 Avoid `= NULL` / 5 `NOT EXISTS` / 6 Half-open intervals / 7 `LEFT JOIN` filter placement / 8 `COUNT` on `OUTER JOIN`
- Item 9 Fan-out / 10 `GROUP BY` / 11 Unique `ORDER BY` / 12 Implicit type conversions
- Test data for verifying correctness

Apply this chapter before tuning performance. Whenever a rewrite changes results (such as `NULL` handling or row deduplication), explicitly document the change in the report.

## Item 4: Never Write `= NULL`; Use IS [NOT] DISTINCT FROM
- **Rule**: Test nullability with `IS NULL` / `IS NOT NULL`. When comparing nullable values as values, use `IS [NOT] DISTINCT FROM`.
- **Why**: `NULL` means "unknown", so `x = NULL` always evaluates to `NULL` (falsy in `WHERE`). `a <> b` drops rows where either side is `NULL`.
```sql
-- Bad: returns 0 rows
SELECT id FROM users WHERE deleted_at = NULL;
-- Bad: misses rows where old_email is NULL (initial registration)
SELECT id FROM users WHERE email <> old_email;
-- Good
SELECT id FROM users WHERE deleted_at IS NULL;
SELECT id FROM users WHERE email IS DISTINCT FROM old_email;
```
- **Dialects**: PostgreSQL, SQLite (`IS` / `IS NOT` also work), and SQL Server 2022+ support `IS DISTINCT FROM`. MySQL uses `NOT (a <=> b)`.
- **Note**: `IS DISTINCT FROM` is harder to index than `=`. For join predicates, consider non-nullable columns or `COALESCE`. For row values, `IS NULL` and `IS NOT NULL` are not logical opposites (if only some fields are `NULL`, both return false).
- Source: https://www.postgresql.org/docs/18/functions-comparison.html

## Item 5: Prefer NOT EXISTS Over NOT IN (Subquery)
- **Rule**: Express "no matching row exists" with `NOT EXISTS`.
- **Why**: If the subquery returns even a single `NULL`, `NOT IN` matches zero rows. PostgreSQL also cannot convert `NOT IN` subqueries to an anti-join, causing severe slowdowns as data grows.
```sql
-- Bad: if orders.customer_id has even one NULL, returns empty result
SELECT c.id FROM customers c
WHERE c.id NOT IN (SELECT o.customer_id FROM orders o);
-- Good
SELECT c.id FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id);
```
- **Rewrite note**: If the original `NOT IN` was returning empty results due to `NULL`, `NOT EXISTS` changes the result—that is a bug fix, so document it in the report. `LEFT JOIN ... WHERE o.id IS NULL` has the same anti-join semantics.
- Constant lists guaranteed to have no `NULL` (e.g., `status NOT IN ('a', 'b')`) are safe.
- Source: https://wiki.postgresql.org/wiki/Don't_Do_This

## Item 6: Use Half-Open Intervals (`>=` and `<`) for Timestamps
- **Rule**: Express timestamp ranges as `col >= :start AND col < :end`.
- **Why**: `BETWEEN` is inclusive on both ends. `BETWEEN '2026-11-01' AND '2026-11-30'` misses everything after `00:00:00` on Nov 30, while using `'2026-12-01 00:00:00'` double-counts midnight rows in both months.
```sql
-- Bad
WHERE created_at BETWEEN '2026-11-01' AND '2026-11-30 23:59:59'
-- Good (monthly aggregation)
WHERE created_at >= TIMESTAMPTZ '2026-11-01 00:00:00+09'
  AND created_at <  TIMESTAMPTZ '2026-12-01 00:00:00+09'
```
- Always define which timezone a "day" belongs to (include offsets for `timestamptz`). In PostgreSQL, `date(ts)`, `ts::date`, `date_trunc('day', ts)`, and offset-less string literals (`'2026-11-01'`) depend on the **session `TimeZone`**. If the session is in UTC, rows from 00:00–09:00 JST are bucketed into the previous day. Make the business timezone explicit:
```sql
WHERE created_at >= (DATE '2026-11-01')::timestamp AT TIME ZONE 'Asia/Tokyo'
  AND created_at <  (DATE '2026-12-01')::timestamp AT TIME ZONE 'Asia/Tokyo'
-- Daily aggregation
GROUP BY (created_at AT TIME ZONE 'Asia/Tokyo')::date
```
(Verified on PG18.6: under `SET TimeZone = 'UTC'`, `date(TIMESTAMPTZ '2026-11-01 03:00+09')` yields `2026-10-31`, whereas `(ts AT TIME ZONE 'Asia/Tokyo')::date` yields `2026-11-01`. MySQL `DATETIME` stores no timezone, so convert boundaries to match the storage convention, e.g., UTC.) For pure `date` columns, `BETWEEN` is not wrong, but using half-open intervals everywhere prevents breakage if column types change.
- Sources: https://wiki.postgresql.org/wiki/Don't_Do_This, *Effective SQL* Item 27

## Item 7: Put Right-Table Filters for LEFT JOIN in ON
- **Rule**: Put predicates filtering the right-hand table in `ON`. Put them in `WHERE` only when you want rows that matched the right table (in which case write `INNER JOIN`).
- **Why**: `WHERE` runs after the join, discarding unmatched rows where right-table columns are `NULL` and silently turning `LEFT JOIN` into `INNER JOIN`.
```sql
-- Bad: drops customers with no orders this month
SELECT c.id, count(o.id)
FROM customers c LEFT JOIN orders o ON o.customer_id = c.id
WHERE o.created_at >= :month_start
GROUP BY c.id;
-- Good
SELECT c.id, count(o.id)
FROM customers c
LEFT JOIN orders o
  ON o.customer_id = c.id AND o.created_at >= :month_start
GROUP BY c.id;
```
- Exception: `WHERE o.id IS NULL` (anti-join) belongs in `WHERE`.
- Source: *Effective SQL* Item 29

## Item 8: Count a Right-Table Column on OUTER JOIN
- **Rule**: After a `LEFT JOIN`, count rows with `count(right_table.non_null_col)`.
- **Why**: `count(*)` counts unmatched rows (where the right side is all `NULL`) as `1`. In the Good example above, `count(*)` would report `1` for customers with zero orders.
- For "fewer than N" filters (`HAVING count(o.id) < 3`), verify whether zero-count rows should be included (*Effective SQL* Item 35).
- Source: *Effective SQL* Item 34

## Item 9: Pre-Aggregate Before Joining to Avoid Fan-Out; Never Mask with DISTINCT
- **Rule**: When joining two or more one-to-many child tables and aggregating, aggregate each child table first (via CTE or `LATERAL`) before joining. Never paper over duplicate rows with `DISTINCT`.
- **Why**: Joining `orders × line_items × payments` multiplies rows (Cartesian product per order), inflating `SUM` by multiples. `DISTINCT` can also collapse legitimately identical values and hides the root cause.
```sql
-- Bad: an order with 3 line items and 2 payments inflates totals 6x
SELECT o.id, sum(li.qty * li.price) AS total, sum(p.amount) AS paid
FROM orders o
JOIN line_items li ON li.order_id = o.id
JOIN payments p ON p.order_id = o.id
GROUP BY o.id;
-- Good
WITH li AS (SELECT order_id, sum(qty * price) AS total FROM line_items GROUP BY order_id),
     p  AS (SELECT order_id, sum(amount) AS paid FROM payments GROUP BY order_id)
SELECT o.id, coalesce(li.total, 0) AS total, coalesce(p.paid, 0) AS paid
FROM orders o
LEFT JOIN li ON li.order_id = o.id
LEFT JOIN p  ON p.order_id = o.id;
```
- **Warning signs**: "Adding `DISTINCT` fixed it", "the `SUM` doesn't add up", "more rows than expected."
- Source: General principle (*Effective SQL* Ch. 5; *SQL Antipatterns* "Spaghetti Query")

## Item 10: Respect Functional Dependency in GROUP BY
- **Rule**: Every non-aggregated column in `SELECT`, `HAVING`, or `ORDER BY` must appear in `GROUP BY` or be functionally dependent on the `GROUP BY` columns (e.g., primary key).
- **Why**: Non-dependent columns yield an indeterminate row's value within each group. MySQL rejects this by default via `ONLY_FULL_GROUP_BY`. Use `ANY_VALUE()` only when all values in the group are known to be identical; disabling `ONLY_FULL_GROUP_BY` silently returns arbitrary values.
- **Dialects**: SQLite returns an arbitrary row's value for non-aggregated columns (or the matching row's value when paired with `max()` / `min()`). PostgreSQL and SQL Server reject it (PostgreSQL allows columns from the same table when grouping by its primary key).
- To retrieve "the latest row per group", use window functions or `LATERAL` (Item 16), or `DISTINCT ON` in PostgreSQL—not `GROUP BY`.
- Source: https://dev.mysql.com/doc/refman/8.4/en/group-by-handling.html

## Item 11: Use a Unique ORDER BY with LIMIT and Pagination
- **Rule**: Always make `ORDER BY` deterministic when using `LIMIT`, `OFFSET`, or keyset pagination (append the primary key as a tie-breaker).
- **Why**: "When using LIMIT, it is important to use an ORDER BY clause that constrains the result rows into a unique order. Otherwise you will get an unpredictable subset of the query's rows." Tied rows straddling a page boundary can appear twice or vanish.
```sql
-- Bad
SELECT id, title FROM articles ORDER BY published_at DESC LIMIT 20 OFFSET 40;
-- Good
SELECT id, title FROM articles ORDER BY published_at DESC, id DESC LIMIT 20 OFFSET 40;
```
- If `LIMIT 1` without `ORDER BY` intentionally means "any single row", document that intent explicitly.
- Source: https://www.postgresql.org/docs/18/queries-limit.html

## Item 12: Avoid Implicit Type Conversions; Match Parameter Types
- **Rule**: Compare columns against literals and parameters of the exact same type—strings for string columns, `timestamptz` for `timestamptz` columns.
- **Why**: In MySQL, comparing a string column to a number disables index usage (because `'1'`, `' 1'`, and `'1a'` all convert to `1`) and causes unintended matches. This also happens when drivers send timestamps as strings or ORMs infer mismatched types.
```sql
-- Bad (MySQL, phone is VARCHAR)
SELECT id FROM users WHERE phone = 0312345678;
-- Good
SELECT id FROM users WHERE phone = '0312345678';
```
- **Verified (MySQL 8.4.13)**: Joining `VARCHAR` `order_ref` to `BIGINT` `orders.id` produced `cast(e.order_ref as double) = cast(o.id as double)` and forced a full scan of `order_ref`. Rewriting to `e.order_ref = CAST(o.id AS CHAR)` switched to `Covering index lookup on e using order_ref`. The root fix is aligning column types (`effective-rdb`).
- **Behavior change on rewrite**: Switching from numeric to string comparison excludes rows like `'00124'` or `' 124'` that matched numerically but not as strings. Document this under "Behavior Changes" and pre-check affected row counts on a replica using a query like `WHERE order_ref <> CAST(CAST(order_ref AS UNSIGNED) AS CHAR)`.
- **Strict-mode DML**: Even a single non-numeric string (`'123abc'`) causes an `UPDATE`/`DELETE` with implicit numeric conversion to fail the entire statement with `ERROR 1292` (whereas `SELECT` only emits a warning; verified on MySQL 8.4.13).
- Comparing columns with different charsets or collations can also trigger conversions that disable indexes (check for `cast(... charset ...)` in the plan).
- **Dialects**: PostgreSQL mostly rejects implicit string-to-number comparisons with an error. SQL Server applies data-type precedence and may convert the column side, disabling indexes (e.g., `nvarchar` parameter against a `varchar` column).
- Source: https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html

## Test Data for Verifying Correctness (Item 57)
Validate query correctness against a small dataset containing all of these edge cases:

| Case | Rows to Include |
|---|---|
| `NULL` | `NULL` in join keys, comparison columns, and `NOT IN` subquery columns |
| Zero matches | Parent rows with zero children (`LEFT JOIN`, `COUNT`, `HAVING`) |
| Duplicates / fan-out | A parent with multiple rows in two distinct child tables |
| Ties | Enough rows with identical `ORDER BY` values to straddle a page boundary |
| Range boundaries | Exact boundary timestamps (`00:00:00`) and dates across timezone offsets |
