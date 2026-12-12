# Chapter 5: Measuring

## Contents
- Item 26 Reading `EXPLAIN` / 27 `EXPLAIN ANALYZE` executes the statement / 28 Finding slow queries / 29 Statistics / 30 Generic plans & skew / 31 Production-like data volume
- Reading plans across DBMSs
- How to report measurements

## Item 26: Inspect Estimated vs. Actual Row Counts in EXPLAIN (ANALYZE, BUFFERS)
- **Rule**: Start every performance investigation by comparing estimated (`rows=`) against actual (`actual ... rows=`) row counts. Nodes with large discrepancies are usually the root cause of bad plans.
- **Reading PostgreSQL plans**:
  - "The thing that's usually most important to look for is whether the estimated row counts are reasonably close to reality."
  - When `loops > 1`, `actual time` and `rows` are per-loop averages—**multiply by `loops`** for totals (check whether the inner side of a Nested Loop runs 10,000 times).
  - `BUFFERS`: `shared hit` (cache) vs. `read` (disk). In PG18, `EXPLAIN ANALYZE` prints `BUFFERS` automatically (disable with `BUFFERS OFF`).
  - High `Rows Removed by Filter` → index is only a filter predicate or missing (Item 20).
  - High `Heap Fetches` on `Index Only Scan` → stale visibility map (`VACUUM` needed) or `INCLUDE` isn't paying off.
  - `Index Searches > 1` (PG18) → skip scan or multiple lookups for an `IN` list.
  - `Sort Method: external merge` → spilled to disk because `work_mem` was exceeded.
```sql
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)        -- SETTINGS prints non-default config values
SELECT ...;
```
- Sources: https://www.postgresql.org/docs/18/using-explain.html, https://www.postgresql.org/docs/18/release-18.html

## Item 27: Remember EXPLAIN ANALYZE Executes the Statement
- **Rule**: Never run `EXPLAIN ANALYZE` on production or shared databases. Even locally, wrap DML (`INSERT`/`UPDATE`/`DELETE`/`MERGE`) in `BEGIN; ... ROLLBACK;`. On production, use plain `EXPLAIN` (estimates only, does not execute).
- **Why**: PostgreSQL: "because EXPLAIN ANALYZE actually runs the query, any side-effects will happen as usual" (`DELETE` deletes rows). MySQL: the manual only states "EXPLAIN ANALYZE runs a statement" without documenting whether DML changes persist; it applies to `SELECT`, **multi-table** `UPDATE`/`DELETE`, and `TABLE` (single-table `DELETE` fails on 8.4.13 with `<not executable by iterator executor>`). While local tests on 8.4.13 did not persist multi-table DML modifications, this is undocumented and may vary by version. In both DBMSs, heavy `SELECT`s add production load and locks—and in MySQL, **the same locks as the real statement are acquired even if changes do not persist** (measured locally on 8.4.13: `EXPLAIN ANALYZE` on a multi-table `DELETE` held X locks on all ~1M scanned rows and S locks on the joined table until `ROLLBACK`, verified via `performance_schema.data_locks`). Running it in production can reproduce the very outage you are investigating.
```sql
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) DELETE FROM sessions WHERE expires_at < now() - interval '30 days';
ROLLBACK;
```
- Note that `ROLLBACK` does not undo external side effects triggered by triggers, sequence increments, or lock waits already suffered by other sessions.
- Sources: https://www.postgresql.org/docs/18/using-explain.html, https://dev.mysql.com/doc/refman/8.4/en/explain.html

## Item 28: Find Slow Queries by Total Execution Time
- **Rule**: Do not guess which queries are slow—inspect normalized query statistics sorted by both total time (overall system load) and mean time (single-request latency).
```sql
-- PG: add 'pg_stat_statements' to shared_preload_libraries, restart, then CREATE EXTENSION pg_stat_statements;
SELECT query, calls, round(total_exec_time) AS total_ms, round(mean_exec_time, 2) AS mean_ms, rows,
       round(100.0 * shared_blks_hit / nullif(shared_blks_hit + shared_blks_read, 0), 1) AS hit_pct
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 20;
```
- Viewing other users' query text requires `pg_read_all_stats`. Never call `pg_stat_statements_reset()` unprompted on shared environments.
- Fast queries executed tens of thousands of times (N+1, Item 32) surface when sorted by total time.
- Log plans of individual slow executions with PostgreSQL's `auto_explain` extension.
- **Dialects**: SQL Server uses Query Store (enabled by default on new DBs since 2022). MySQL uses `performance_schema` statement digests, the `sys` schema, and the slow query log.
- Sources: https://www.postgresql.org/docs/18/pgstatstatements.html, https://learn.microsoft.com/en-us/sql/relational-databases/performance/parameter-sensitive-plan-optimization

## Item 29: Keep Statistics Fresh and Use CREATE STATISTICS for Correlated Columns
- **Rule**: When row estimates are off, first run `ANALYZE <table>` and compare (on local/staging; in production this is an ops decision). When filtered columns are correlated (e.g., `city` and `zip`), create extended statistics.
- **Why**: Planners assume column predicates are independent. Multiplying selectivities of correlated equality predicates underestimates row counts by orders of magnitude, misleading the planner into slow Nested Loops.
```sql
CREATE STATISTICS addr_city_zip (dependencies, mcv) ON city, zip FROM addresses;
ANALYZE addresses;
```
- `dependencies` helps only with equality and `IN` against constants (not ranges, `LIKE`, or column-to-column comparisons). Create extended statistics only for column pairs causing bad plans (they add `ANALYZE` and planning cost).
- For heavily skewed columns, raise `ALTER TABLE ... ALTER COLUMN ... SET STATISTICS 500` (default `default_statistics_target` is 100).
- Also run `ANALYZE` after bulk loads and after `pg_upgrade` to PG18 (extended statistics are not carried over). In SQLite, run `PRAGMA optimize` before closing connections and after `CREATE INDEX`.
- Sources: https://www.postgresql.org/docs/18/planner-stats.html, https://www.sqlite.org/pragma.html#pragma_optimize

## Item 30: Watch for Generic Plans with Skewed Values
- **Rule**: If a prepared statement's latency varies wildly by parameter value, suspect a generic plan (built without knowing parameter values).
- **PostgreSQL**: The first 5 executions build custom plans to measure average cost; thereafter, if a generic plan's cost is comparable, PostgreSQL switches to the generic plan (`EXPLAIN EXECUTE` shows `$1` for generic plans). For severely skewed queries only, use `SET LOCAL plan_cache_mode = force_custom_plan` (trades planning time for better plans). PL/pgSQL `EXECUTE` replans every time.
- **SQL Server**: Parameter sniffing. Since 2022 (compat level 160+), Parameter Sensitive Plan (PSP) optimization caches multiple plans across cardinality buckets for equality predicates; 2025 (level 170) extends this to DML.
- **PG19**: `pg_plan_advice` (plan hints) is slated for PG19 (as of RC). Until then, fix plans via statistics (Item 29) and query rewrites.
- Sources: https://www.postgresql.org/docs/18/sql-prepare.html, https://www.postgresql.org/docs/18/plpgsql-statements.html, https://learn.microsoft.com/en-us/sql/relational-databases/performance/parameter-sensitive-plan-optimization

## Item 31: Measure with Production-Like Data Volume
- **Rule**: Measure performance with row counts and value distributions resembling production. Never extrapolate small-table `EXPLAIN` plans to production.
- **Why**: "results on a toy-sized table cannot be assumed to apply to large tables." On a few hundred rows, a sequential scan is optimal and indexes will not be chosen.
```sql
-- PG: generate synthetic high-volume data (never copy real production data)
INSERT INTO orders (customer_id, status, total, created_at)
SELECT (random() * 100000)::int + 1,
       (ARRAY['open','paid','paid','paid','refunded'])[1 + (random() * 4)::int],
       round((random() * 50000)::numeric, 0),
       now() - random() * interval '365 days'
FROM generate_series(1, 1000000);
ANALYZE orders;
```
- Match value skew too—uniform random data will not reproduce skew-induced bad plans (Item 30).
- `EXPLAIN ANALYZE` excludes network transfer (PG17+ adds `SERIALIZE` to include output serialization) and adds measurement overhead of its own.
- Source: https://www.postgresql.org/docs/18/using-explain.html

## Reading Plans Across DBMSs
| DBMS | Without Executing | With Execution | Key Signals |
|---|---|---|---|
| PostgreSQL | `EXPLAIN` | `EXPLAIN (ANALYZE, BUFFERS)` | Estimated vs. actual `rows`, `loops`, `Rows Removed by Filter`, `BUFFERS` |
| MySQL 8.4 / 9.7 | `EXPLAIN` (`FORMAT=TREE` / `JSON`) | `EXPLAIN ANALYZE` (`TREE` only; `SELECT`, multi-table `UPDATE`/`DELETE`, `TABLE`) | `type` (`ALL` = full scan), `key`, `rows`, `filtered`, `Extra` (`Using filesort` / `temporary`) |
| SQLite | `EXPLAIN QUERY PLAN` | (No actual-plan mode; use `.timer on`) | `SCAN` (full table) vs. `SEARCH ... USING INDEX`, `USE TEMP B-TREE FOR ORDER BY` |
| SQL Server | Estimated execution plan | Actual execution plan, `SET STATISTICS IO, TIME ON` | Estimated vs. actual rows, Key Lookup, warnings (implicit conversion, memory spills) |

MySQL `type`/`Extra` and SQL Server plan indicators reflect standard documentation; check the respective manual for version-specific details.

## How to Report Measurements
- **Measured**: Environment (e.g., local PG18, 1M synthetic rows), before/after execution time and `BUFFERS`, and key plan node changes.
- **Not measured (Hypothesis)**: Expected effect and reasoning (e.g., `Seq Scan` → `Index Scan`), plus the exact `EXPLAIN` command and metrics to inspect.
