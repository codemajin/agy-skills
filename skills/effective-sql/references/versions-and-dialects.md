# Chapter 1: Foundations and Dialects

## Contents
1. Version Information (Verified 2026-11)
2. Items 1–3
3. Dialect Quick Reference
4. What to Recheck After Upgrading

## 1. Version Information (Verified 2026-11)

| DBMS | Current | Notes |
|---|---|---|
| PostgreSQL | 18.6 (2026-08-13); 17.11 / 16.15 / 15.19 also supported | 14 reached EOL on 2026-11-12. **19 is at RC1 (2026-10-15), with GA scheduled for 2026-11-19** |
| MySQL | 9.7 LTS (9.7.4, 2026-10-20), 8.4 LTS | 8.0 reached EOL on 2026-04-30. 9.7 is the last sequential version; subsequent Innovation releases use `YY.M` (`26.7`, `26.10`). Cannot skip LTS versions when upgrading (`8.4 → 9.7`) |
| SQLite | 3.54.1 (2026-10-16) | Embedded: always check the version bundled with the runtime (e.g., Python `sqlite3.sqlite_version`) |
| SQL Server | 2025 (17.x, GA 2025-11) | Extended PSP optimization requires compatibility level 170+ |

Query-relevant PG18 changes: B-tree skip scan, `OR` to `= ANY` array conversion, self-join elimination, `IN (VALUES ...)` to `= ANY` conversion, asynchronous I/O, `EXPLAIN ANALYZE` auto-enabling `BUFFERS`, `old` / `new` in `RETURNING`, `uuidv7()`, `pg_upgrade` preserving statistics (excluding extended statistics), and MD5 password deprecation.
PG17: `transaction_timeout`, `MERGE ... RETURNING` and `merge_action()`, faster B-tree `IN`-list searches, `COPY ... ON_ERROR ignore`, `EXPLAIN` `SERIALIZE` / `MEMORY`.
PG19 (as of RC, not final): `pg_plan_advice` (plan hints), `ON CONFLICT DO SELECT`, window-function `IGNORE NULLS`, `REPACK`. `GROUP BY ALL` and `UPDATE/DELETE FOR PORTION OF` were removed from 19.
Sources: https://www.postgresql.org/docs/18/release-18.html, https://www.postgresql.org/docs/17/release-17.html, https://www.postgresql.org/about/news/postgresql-19-rc-1-released-3409/, https://dev.mysql.com/doc/refman/9.7/en/mysql-releases.html, https://www.sqlite.org/

## 2. Items

### Item 1: Confirm DBMS and Version Before Writing
- **Rule**: Establish the DBMS and version before writing SQL and state them at the top of the output. If unknown, assume PostgreSQL 18 and state that explicitly.
- **Why**: Upserts, `RETURNING`, `FILTER`, `LATERAL`, row-value comparisons, and `EXPLAIN` output differ across dialects and versions. Version-blind advice either fails to run or performs poorly elsewhere.
- **How to check**: `SELECT version();` (PG/MySQL), `SELECT sqlite_version();`, `SELECT @@VERSION;` (SQL Server). In repositories, inspect `docker-compose` `image:`, managed DB config, driver versions, and migration dialects.

### Item 2: Default to Standard SQL; Version-Annotate Dialect Features
- **Rule**: Prefer standard syntax (`JOIN ... ON`, `CASE`, `COALESCE`, `FETCH FIRST`/`LIMIT`, window functions) by default. When using dialect-specific features (`ON CONFLICT`, `RETURNING`, `DISTINCT ON`, `= ANY(array)`), confirm version support and note the version in a comment or the report.
- **Why**: Dialect features are powerful, but they are the exact places that break during migrations or upgrades; marking them makes portability boundaries clear.
- **Dialects**: Consult the quick reference below.

### Item 3: Format and Lint SQL as Code
- **Rule**: Match existing repository conventions for keyword/identifier casing, indentation, and clause layout. If none exist, follow SQLFluff defaults (`sqlfluff lint --dialect postgres`, `sqlfluff fix`). Use lowercase `snake_case` identifiers that never require quoting.
- **Why**: PostgreSQL folds unquoted identifiers to lowercase; mixed-case names require quoting everywhere and break tooling (PG wiki "Don't Do This"). Consistent formatting makes logic changes stand out in diffs.
- **Tooling**: SQLFluff 4.5.0 (2026-10-30, Python 3.10+, configured via `.sqlfluff`, supports dbt/Jinja templates). Sources: https://pypi.org/project/sqlfluff/, https://wiki.postgresql.org/wiki/Don't_Do_This

## 3. Dialect Quick Reference

| Feature | PostgreSQL 18 | MySQL 8.4 / 9.7 | SQLite 3.54 | SQL Server 2025 |
|---|---|---|---|---|
| Top N rows | `LIMIT n` / `FETCH FIRST n ROWS ONLY` | `LIMIT n` | `LIMIT n` | `TOP (n)` / `OFFSET 0 ROWS FETCH NEXT n ROWS ONLY` |
| Indexed row-value comparison | Yes | Poor → expand to `a > x OR (a = x AND b > y)` | Yes (3.15+) | No row values → expand |
| Aggregate `FILTER` | Yes | No → `SUM(CASE WHEN ... END)` | Yes (3.30+) | No → `CASE` / `IIF` |
| `LATERAL` | Yes | 8.0.14+ | No (correlated subquery) | `CROSS APPLY` / `OUTER APPLY` |
| Upsert | `INSERT ... ON CONFLICT (...) DO UPDATE` | `INSERT ... ON DUPLICATE KEY UPDATE` | `INSERT ... ON CONFLICT` (3.24+; `INSERT ... SELECT` needs `WHERE true`) | `MERGE ... WITH (HOLDLOCK)` or `UPDATE` → `INSERT` |
| Return modified rows | `RETURNING` (`old.*` / `new.*` in 18) | None | `RETURNING` (3.35+, unspecified order) | `OUTPUT inserted.* / deleted.*` |
| Bulk ID filter | `= ANY($1::bigint[])` | `IN (?, ?, ...)` | `IN (?, ...)` or `json_each(?)` | Table-valued parameters, `IN (...)` |
| Limited `UPDATE`/`DELETE` | None (join a `LIMIT`ed CTE) | Single-table `ORDER BY ... LIMIT n` | Optional compile flag (usually off) | `DELETE TOP (n)` |
| Actual execution plan | `EXPLAIN (ANALYZE, BUFFERS)` | `EXPLAIN ANALYZE` (`TREE` only; not single-table `DELETE`) | `EXPLAIN QUERY PLAN` (estimated only) | Actual execution plan, `SET STATISTICS IO, TIME ON` |
| Slow query aggregation | `pg_stat_statements` | `performance_schema` / `sys` schema | — | Query Store (default on for new DBs since 2022) |
| `GROUP BY` strictness | Allows functional dependency (columns of table grouped by PK) | `ONLY_FULL_GROUP_BY` default, `ANY_VALUE()` | Lenient (arbitrary row for non-aggregated columns) | Strict |
| String vs. number comparison | Type error or explicit cast | Implicit cast disables index on string column | Type affinity conversion | Data-type precedence may cast column side |

Sources: https://dev.mysql.com/doc/refman/8.4/en/row-constructor-optimization.html, https://dev.mysql.com/doc/refman/8.4/en/lateral-derived-tables.html, https://dev.mysql.com/doc/refman/8.4/en/group-by-handling.html, https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html, https://dev.mysql.com/doc/refman/8.4/en/delete.html, https://www.sqlite.org/rowvalue.html, https://www.sqlite.org/lang_returning.html, https://www.sqlite.org/lang_upsert.html, https://modern-sql.com/feature/filter, https://use-the-index-luke.com/sql/partial-results/fetch-next-page
SQLite `GROUP BY` leniency, `SQLITE_ENABLE_UPDATE_DELETE_LIMIT`, and SQL Server data-type precedence reflect standard documented behavior; verify version-specific details in the official manuals.

## 4. What to Recheck After Upgrading (See Also Item 60)
- **PG17 → 18**: Skip scan, `OR` conversion, and self-join elimination can change plans—compare `EXPLAIN` on critical queries. Extended statistics (`CREATE STATISTICS`) are not preserved by `pg_upgrade`, so run `ANALYZE`. Full-text and `pg_trgm` indexes may require `REINDEX` if collation providers changed (PG18 release incompatibilities).
- **MySQL 8.0 → 8.4 → 9.7**: Upgrade sequentially across LTS releases. Innovation releases (`26.x`) may remove features or change behavior—use only with strong automated tests.
