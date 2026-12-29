# Review Criteria and Output Formats

## Contents
1. Severity Definitions
2. Review Criteria (with Severity Guidelines)
3. Gaps and Known False Positives of `check_ddl.py`
4. Output Formats

## 1. Severity Definitions
| Severity | Criteria |
|---|---|
| Critical | Data leak or cross-tenant exposure, privilege escalation, production outage, or data loss |
| High | Corrupted/inconsistent data can enter (missing constraints), money/time accuracy bugs, or designs that are expensive to reverse |
| Medium | Maintainability or performance impact (missing FK child indexes, antipatterns, type limits) |
| Low | Naming, comments, and stylistic consistency |

`check_ddl.py` severities are heuristics. Treat this table and section 2 as authoritative; if you adjust a finding's severity, note the rationale in the "Rationale" column.

## 2. Review Criteria
### Integrity (Robustness)
- [High] Every table has a primary key
- [High] Every `*_id` column has an FK (no Keyless Entry), and every FK explicitly declares `ON DELETE`
- [High] Nullable columns have a clear meaning; required columns are `NOT NULL`
- [High] Amounts, quantities, statuses, and periods have `CHECK` constraints; status/column invariants (e.g., `paid` implies `paid_at`) are enforced via `CHECK`
- [High] Natural keys and business uniqueness rules have `UNIQUE` constraints (including `tenant_id` in multitenant schemas)
- [High] No silently unenforced constraints: MySQL < 8.0.16 `CHECK`, or SQLite missing `PRAGMA foreign_keys`
- [Medium] Child-side FK columns are indexed (PostgreSQL, SQLite, SQL Server)

### Data Types
- [High] Monetary values are not floating-point or PostgreSQL `money`
- [High] Timestamps are not PostgreSQL `timestamp` (without time zone) or MySQL `TIMESTAMP` (2038 limit), or a UTC convention is explicitly documented
- [Medium] MySQL character set is `utf8mb4` (not `utf8` / `utf8mb3`)
- [Medium] PostgreSQL does not use `serial`, `char(n)`, arbitrary `varchar(255)`, or `json`
- [Medium] Primary keys are `bigint` (or UUIDv7) rather than 32-bit `int`; InnoDB does not use string UUIDs or random UUIDv4 as PK

### Modeling (Maintainability)
- [Medium] No comma-separated lists, `tag1..n`, EAV, or `*_type` + `*_id` polymorphic associations ([antipatterns.md](antipatterns.md))
- [Medium] Same fact is not duplicated across tables; any denormalization has a documented rationale and sync mechanism
- [Medium] Status/category representation (lookup table / `CHECK` / `enum`) fits the volatility of the values
- [Medium] Soft-deleted tables have partial `UNIQUE` indexes, a retention policy, and default filtering
- [Low] Consistent naming (`snake_case`, `_at` for `timestamptz`, named constraints and indexes)
- [Low] Units and `NULL` meanings are documented in comments

### Security
- [Critical] Application DB user is not `SUPERUSER`, object owner, `GRANT ALL`, or `BYPASSRLS`
- [Critical] Shared-DB multitenancy prevents cross-tenant exposure (RLS `ENABLE` + `FORCE` + `WITH CHECK`, composite FKs)
- [Critical] No plaintext or reversibly encrypted password columns
- [High] PII separation, minimization, encryption, and retention periods are addressed
- [High] PostgreSQL `public` schema does not leave `CREATE` granted to `PUBLIC`
- [Medium] Auditing meets requirements (audit tables are append-only)

### Schema Changes (Migrations)
- [Critical] `DROP COLUMN` / `DROP TABLE` is in a separate deployment after all application references are removed
- [Critical] Renames and type changes are not done in a single step (would break old app instances)
- [High] `lock_timeout` / `lock_wait_timeout` is configured
- [High] PostgreSQL uses `CREATE INDEX CONCURRENTLY`, and `NOT VALID` → `VALIDATE` for FK/`CHECK` additions
- [High] Adding `NOT NULL` to existing large tables or adding `NOT NULL` columns without defaults is phased
- [High] Backfills are batched and idempotent
- [Medium] Every phase has a documented rollback procedure

## 3. Gaps and Known False Positives of `check_ddl.py`
Always inspect manually (cannot be detected by the script):
- Missing `NOT NULL` constraints (depends on business rules)
- Missing `UNIQUE` constraints on natural keys (emails, codes, numbers)
- Missing `CHECK` constraints on amounts, quantities, and statuses
- Missing point-in-time snapshot columns (such as line-item unit prices)
- PII handling and tenant isolation gaps (RLS policy expressions, FKs missing `tenant_id`)
- MySQL `CHECK` constraints neutralized by case-insensitive collations (section 7 of [constraints.md](constraints.md))

Known false positives:
- `FK003`: External system IDs or audit-log `entity_id` columns that intentionally have no FK (audit/history tables are excluded; dismiss others with a brief rationale)
- `MIG001` / `MIG002` / `MIG004`: Newly created empty tables (if `CREATE TABLE` is not in the same invocation, the script treats the table as pre-existing)
- `FK001`: Child-side index defined in another file not passed to the checker. Pass the full schema file together, or verify with the query in section 4 of [constraints.md](constraints.md)
- `MIG008`: `lock_timeout` configured at the migration tool or role level (`ALTER ROLE ... SET lock_timeout`)

## 4. Output Formats
If the user specifies target file paths or splits (e.g., DDL in `schema.sql`, rationale in `design.md`), follow their structure and report where each item was placed.
If DDL has not been executed against a real database, state "Syntax unverified (not executed against a live DB)" in the Verification section. If a local disposable environment (e.g., Docker `postgres:18`) is available and safe to use, test it and report the result.

### New Design
1. **Assumptions**: DBMS and version, plus any unconfirmed assumptions
2. **ER Diagram** (Mermaid `erDiagram`) and table-by-table purpose
3. **DDL**: Schemas, roles, tables, constraints, indexes, RLS, and comments in directly executable order
4. **Design Decisions**: Any departures from the defaults in the Decision Table with rationale (ID strategy, status representation, deletion strategy, tenancy model)
5. **Verification**: Checks executed (`check_ddl.py` results) and checks not run

### Review
1. **Assumptions**: DBMS and version, scope reviewed
2. **Findings Table**:

   | # | Severity | Target (table.column / line) | Issue | Rationale | Remediation |
   |---|---|---|---|---|---|
   | 1 | High | `orders.total` | `FLOAT` money column | Binary floating-point rounding errors (*SQL Antipatterns*: Rounding Errors) | Change to `DECIMAL(19,4)` (see phased migration below) |

3. **Revised DDL**: Depends on whether the schema is live in production:
   - Not live (in development / can rebuild) → Complete corrected DDL
   - Live in production or unknown → Complete corrected DDL as the "target state" plus an overview of the phased migration plan ([migrations.md](migrations.md)). State which assumption was made
4. **Verification**: `check_ddl.py` findings adopted vs. dismissed as false positives, plus tools not run

### Schema Change (Migration Plan)
1. **Assumptions**: DBMS and version, table scale, downtime tolerance
2. **Phase Table** (format in section 7 of [migrations.md](migrations.md))
3. **SQL and Application Changes per Phase**
4. **Verification Queries** (remaining backfill count, `INVALID` indexes, constraint validation status)
5. **Note that production execution is left to the user**, with a recommendation to test on staging first
