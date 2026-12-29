# Safe Schema Changes (Migrations)

## Contents
1. Principle: expand → migrate → contract
2. Common Preamble (Timeouts) and Lock Strength
3. Recipes (PostgreSQL) (including rename sync triggers and defaults when unable to ask)
4. Recipes (MySQL)
5. SQLite
6. Backfills
7. Writing a Migration Plan
8. Tools

## 1. Principle: expand → migrate → contract
Based on Parallel Change (Danilo Sato, 2014). Because applications and databases cannot be deployed atomically at the exact same instant, each phase must support both "old app + new schema" and "new app + old schema":
1. **expand**: Add new columns, tables, or constraints in a backward-compatible way (nullable, with a constant default, or `NOT VALID`).
2. **migrate**: Move the application to the new shape (dual-write → backfill → switch reads). This is the longest phase.
3. **contract**: Verify no old application instances remain, then drop the old columns or constraints.
Each phase must be a separate deployment (separate migration file).

## 2. Common Preamble (Timeouts) and Lock Strength
When DDL queues waiting for a lock, all subsequent normal queries queue behind it and stall. Fail fast and retry rather than blocking traffic.
```sql
-- PostgreSQL (top of migration)
SET lock_timeout = '10s';        -- Strong Migrations recommendation; shorten for busy tables (e.g., 3s)
SET statement_timeout = '1h';    -- Allow long-running operations like backfills or VALIDATE
```
```sql
-- MySQL
SET SESSION lock_wait_timeout = 10;
```
Choosing timeout values: DDL taking `ACCESS EXCLUSIVE` (table below) blocks subsequent reads and writes even while waiting to acquire the lock. On large, continuously written tables, use 2–5 seconds and retry after a pause if it fails. During maintenance windows or on small tables, 10 seconds is fine.

PostgreSQL lock strengths (from official Explicit Locking and `ALTER TABLE` docs):

| DDL | Lock | Reads | Writes |
|---|---|---|---|
| `ADD COLUMN`, `DROP COLUMN`, `ALTER COLUMN TYPE`, `SET NOT NULL`, `RENAME`, `ADD CHECK` (without `NOT VALID`), most `ALTER TABLE` | `ACCESS EXCLUSIVE` | Blocked | Blocked |
| `CREATE INDEX` (without `CONCURRENTLY`) | `SHARE` | Allowed | Blocked |
| `ADD FOREIGN KEY` (both child and parent tables), `CREATE TRIGGER` | `SHARE ROW EXCLUSIVE` | Allowed | Blocked |
| `CREATE INDEX CONCURRENTLY`, `VALIDATE CONSTRAINT` | `SHARE UPDATE EXCLUSIVE` | Allowed | Allowed |

- Restrict `ACCESS EXCLUSIVE` operations to instant metadata-only changes; split table scans and rewrites into weaker-lock steps (`NOT VALID` → `VALIDATE`, `CONCURRENTLY`).
- Putting `VALIDATE` and `SET NOT NULL` in the same transaction holds the stronger lock until transaction commit. Split them into separate transactions (separate migration files).
- Adding an FK also locks the referenced parent table (e.g., `customers`). Check whether the parent table is high-traffic.

In PgBouncer transaction-pooling mode, session-level `SET` does not persist across transactions; set the default on the migrator role instead: `ALTER ROLE app_migrator SET lock_timeout = '10s';`.

## 3. Recipes (PostgreSQL)
| Goal | Safe Procedure |
|---|---|
| Add nullable column | Plain `ADD COLUMN` (metadata-only) |
| Add column with constant default | Plain `ADD COLUMN ... DEFAULT 'x'` (PG11+: no table rewrite) |
| Add column with volatile default (function other than `now()`, e.g. `gen_random_uuid()`) | Add without default → `ALTER COLUMN SET DEFAULT` → backfill existing rows |
| Add `NOT NULL` column | Add with constant default. If no default exists: add nullable → backfill → "Make existing column NOT NULL" below |
| Make existing column `NOT NULL` | `ADD CONSTRAINT x_nn CHECK (col IS NOT NULL) NOT VALID` → separate migration: `VALIDATE CONSTRAINT x_nn` → `ALTER COLUMN col SET NOT NULL` (PG12+ skips scan when validated `CHECK` exists) → `DROP CONSTRAINT x_nn`. PG18 supports `NOT NULL NOT VALID` directly |
| Create index | `CREATE INDEX CONCURRENTLY` (outside a transaction; disable migration tool's transaction wrapper). On failure, an `INVALID` index remains—inspect, `DROP INDEX CONCURRENTLY`, and recreate |
| Drop index | `DROP INDEX CONCURRENTLY` |
| Add `UNIQUE` constraint | `CREATE UNIQUE INDEX CONCURRENTLY x_key ON t (col)` → `ALTER TABLE t ADD CONSTRAINT x_key UNIQUE USING INDEX x_key` |
| Add foreign key | `ADD CONSTRAINT ... FOREIGN KEY ... NOT VALID` → separate migration: `VALIDATE CONSTRAINT` (validates existing rows under weaker lock). Create child-side index first with `CONCURRENTLY` |
| Add `CHECK` constraint | `ADD CONSTRAINT ... CHECK (...) NOT VALID` → `VALIDATE CONSTRAINT` |
| Rename column | Use the "Rename Sync" procedure below—never rename in one step: add new column → sync/dual-write → backfill → switch reads to new column → stop writing old column → drop old column. Only use a direct rename if downtime is acceptable (no old app running) or with a compatibility view |
| Rename table | Create new table and migrate using the same phases. Short-term compatibility can use an updatable view under the old name |
| Change column type | Anything requiring a table rewrite (everything except safe widenings like `varchar(n)` → `text` or increasing `varchar` length) uses the new-column pattern like rename |
| Tighten length limit (`text` → `varchar(500)`, `varchar(1000)` → `varchar(500)`) | Keep the type and add `CHECK (char_length(col) <= 500) NOT VALID` → `VALIDATE`. Fix violating rows first. If the original type is unknown, inspect schema/migration history; if still unknown, state "assumed `text`" |
| Drop column | First deploy application/ORM changes removing all references (e.g., Rails `ignored_columns`) → then `DROP COLUMN` in a later migration |
| Rename enum value | Add new value → update code to handle both → backfill → stop using old value (cannot delete enum values) |
| Add `STORED` generated column | Causes a table rewrite. Use a regular column + trigger, or `VIRTUAL` (PG18, not indexable) |
| Add `json` column | Use `jsonb` instead |

### Rename Sync (Running Old and New Columns in Parallel)
While old app instances (reading/writing the old column) and new app instances (using the new column) coexist, synchronize both columns with a database trigger. Once the trigger is in place, the new app can be deployed safely at any time. Making the new column `NOT NULL` can wait until the new app writes exclusively to the new column. Because a trigger guarantees consistency before app-level dual writes, **default to the trigger approach** (phases: add new column + trigger → backfill → set new column `NOT NULL` → switch app to new column → verify no old app remains → drop trigger and old column).
```sql
SET lock_timeout = '3s';
ALTER TABLE orders ADD COLUMN customer_name text;

CREATE FUNCTION orders_sync_customer_name() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    NEW.customer_name := COALESCE(NEW.customer_name, NEW.name);
    NEW.name          := COALESCE(NEW.name, NEW.customer_name);
  ELSIF NEW.customer_name IS DISTINCT FROM OLD.customer_name THEN   -- new app updated new column
    NEW.name := NEW.customer_name;
  ELSIF NEW.name IS DISTINCT FROM OLD.name THEN                     -- old app updated old column
    NEW.customer_name := NEW.name;
  END IF;
  RETURN NEW;
END $$;
-- BEFORE trigger mutates NEW in place, so no recursion occurs
CREATE TRIGGER orders_sync_customer_name BEFORE INSERT OR UPDATE ON orders
  FOR EACH ROW EXECUTE FUNCTION orders_sync_customer_name();
```
- `CREATE TRIGGER` acquires `SHARE ROW EXCLUSIVE` (blocks writes), so always set `lock_timeout`.
- Backfill in batches: `UPDATE orders SET customer_name = name WHERE customer_name IS NULL AND id BETWEEN ...`.
- Do not use ORM single-step renames (such as Rails `rename_column`).

### Defaults When Unable to Ask the User
When adding a `NOT NULL` column, the value for existing rows is a business decision—ask if possible. If a single constant works for all existing rows, prefer "add with constant default" (metadata-only on PG11+). When you cannot ask:
- Use a placeholder value (e.g., `'unknown'` or an initial domain status) and note in Assumptions: "Assumed placeholder; replace with the business-defined value."
- If existing rows may need values derived from other columns, also include the alternative sequence: add nullable → compute and backfill → set `NOT NULL`.

### When Request Scope Diverges from File Contents
If a migration file contains changes not mentioned in the user's request (indexes, FKs, type changes, etc.), treat the file as authoritative, make every change safe, and note which items were not in the request and can be removed if unintended. Never silently drop them or leave them unsafe.

### PostgreSQL Version Differences
| Feature | Minimum Version |
|---|---|
| `ADD COLUMN` with constant default without table rewrite | 11+ |
| `PROCEDURE` with `COMMIT` | 11+ |
| `ALTER TYPE ... ADD VALUE` inside a transaction | 12+ |
| `SET NOT NULL` skips scan when validated `CHECK (col IS NOT NULL)` exists | 12+ |
| `UNIQUE NULLS NOT DISTINCT`, `ON DELETE SET NULL (cols)`, `security_invoker` views | 15+ |
| Direct `NOT NULL NOT VALID`, `uuidv7()`, `VIRTUAL` generated columns (default), `WITHOUT OVERLAPS` | 18+ |

On PostgreSQL 17 and earlier, avoid PG18-only features (e.g., use the `CHECK` path for `SET NOT NULL`).

## 4. Recipes (MySQL)
- MySQL DDL performs an implicit commit and cannot be rolled back. Put only one DDL statement per migration.
- Do not specify `ALGORITHM=COPY` or `LOCK=SHARED/EXCLUSIVE` (let MySQL choose). Conversely, specifying `ALGORITHM=INSTANT` or `INPLACE` fails fast instead of silently falling back to a table copy, preventing unexpected downtime.
- On MySQL 8.4, adding/dropping columns defaults to `INSTANT` (subject to limits such as `ROW_FORMAT=COMPRESSED` and row-version limits). Renaming a column without changing type or nullability is also `INSTANT`, but expand/contract is still required because old application instances reference the old name.
- Changing column types requires `COPY` (specifying `ALGORITHM=INPLACE` fails with "Cannot change column type INPLACE").
- Columns with expression defaults: add without default → set default → backfill.
- Adding an FK uses `COPY` when `foreign_key_checks=1` (default). Setting `SET foreign_key_checks = 0` allows `INPLACE, LOCK=NONE`, but skips validating existing rows—only use this after pre-validating all rows via query and on a dedicated session (never through a connection pooler).
- Adding a `CHECK` constraint validates all existing rows. For large tables, consider online schema change tools such as `gh-ost` or `pt-online-schema-change` (adoption is the user's decision).
- Renames, type changes, and column drops follow the same expand/contract pattern as PostgreSQL. Sync triggers work in MySQL too (split into `BEFORE INSERT` and `BEFORE UPDATE`; use `NOT (NEW.a <=> OLD.a)` instead of `IS DISTINCT FROM`).
- Character set conversion (`utf8mb3` → `utf8mb4`): `ALTER TABLE ... CONVERT TO CHARACTER SET utf8mb4` copies the table. Check beforehand that 4-byte characters will not cause `VARCHAR` index keys to exceed InnoDB's 3072-byte limit. Use online schema change tools for large tables.

## 5. SQLite
- `ALTER TABLE` supports only `RENAME TO`, `RENAME COLUMN`, `ADD COLUMN` (with restrictions such as no `PRIMARY KEY`/`UNIQUE`), `DROP COLUMN` (when unused by indexes/constraints), and `ALTER COLUMN ... SET/DROP NOT NULL` (SQLite 3.53.0+). For other constraint or type changes, follow the official 12-step procedure: `PRAGMA foreign_keys=OFF` → `BEGIN` → save index/trigger/view definitions from `sqlite_schema` → create `new_X` → `INSERT INTO new_X SELECT ...` → `DROP TABLE X` → `ALTER TABLE new_X RENAME TO X` → recreate indexes/triggers/views → `PRAGMA foreign_key_check` → `COMMIT` → `PRAGMA foreign_keys=ON`. Do not reverse the order by renaming the old table first—that rewrites and breaks triggers, views, and FK references.
- Because SQLite is typically single-process embedded, zero-downtime is rarely required; run migrations transactionally at application startup.

## 6. Backfills
- Never `UPDATE` all rows in one statement (causes long transactions, lock contention, replication lag, and PostgreSQL table bloat).
- Chunk by primary key ranges in small batches (e.g., 1,000–10,000 rows), committing each batch from an outer loop with a pause between batches:
```sql
-- Single batch (:last_id advanced by the script/application)
UPDATE orders SET status = 'unknown'
WHERE id > :last_id AND id <= :last_id + 5000 AND status IS NULL;
```
Commit after every batch; do not use a `DO` block (which runs as a single transaction):
```bash
# Shell loop (pass connection via PG* environment variables)
max=$(psql -XAtc "SELECT coalesce(max(id),0) FROM orders")
for ((last=0; last<max; last+=5000)); do
  psql -X -v ON_ERROR_STOP=1 -c "UPDATE orders SET status='unknown' WHERE id > $last AND id <= $last+5000 AND status IS NULL"
  sleep 0.2
done
```
On PostgreSQL 11+, you can also `CALL` a `PROCEDURE` containing `COMMIT` (must be called outside a transaction).
- Make backfills idempotent (include `AND status IS NULL` in the `WHERE` clause).
- Include a verification query to check progress and remaining rows.

## 7. Writing a Migration Plan
For schema change requests, output the following phase table plus the SQL for each phase:

| Phase | Deploy Unit | Action | Lock / Duration Estimate | Rollback |
|---|---|---|---|---|
| 1 expand | Migration 001 | Add column as nullable | Instant (metadata only) | `DROP COLUMN` |
| 2 | App v2 | Dual-write old and new columns | — | Roll back to v1 |
| 3 | Script | Batched backfill | Row locks only | Not needed (idempotent) |
| 4 | Migration 002 | `CHECK NOT VALID` → `VALIDATE` → `SET NOT NULL` | `VALIDATE` does not block writes | `DROP CONSTRAINT` |
| 5 | App v3 | Switch reads to new column | — | Roll back to v2 |
| 6 contract | Migration 003 | `DROP` old column (after verifying no v2 or older remains) | Instant | Irreversible (restore from backup) |

- Phase numbers and migration file numbers need not match 1:1 (for example, `VALIDATE` lives in its own file). Map them via the "Deploy Unit" column.
- Always place irreversible steps (`DROP`) last, along with their pre-check criteria.
- When the migration tool is unknown, output numbered raw SQL files (`001_....sql`) and note at the top of any `CONCURRENTLY` file: "Execute outside a transaction (disable the migration tool's transaction wrapper)."
- Leave production execution to the user and recommend testing on staging with production-like data volume.

## 8. Tools
- **squawk** (PostgreSQL migration linter): `squawk migrations/*.sql`. Detects non-concurrent index creation, default-value column additions, `varchar` over `text`, `char` usage, direct `UNIQUE` constraint additions, etc. Run `--list-rules` for the full list.
- **Atlas**: `atlas migrate lint` detects destructive changes (DS101–103, errors), data-dependent changes (MF101–104, warnings by default), and lock issues, failing CI with a non-zero exit code.
- **ORM tools**: Strong Migrations (Rails), Django `sqlmigrate`, Prisma `migrate diff`—always inspect the generated SQL.
- This skill's `scripts/check_ddl.py` is a lightweight fallback; prefer the dedicated tools above when available in the project.

Sources: https://martinfowler.com/bliki/ParallelChange.html, https://github.com/ankane/strong_migrations,
https://www.postgresql.org/docs/18/release-18.html, https://atlasgo.io/lint/analyzers, https://squawkhq.com/docs/rules,
https://gocardless.com/blog/zero-downtime-postgres-migrations-the-hard-parts/, https://www.postgresql.org/docs/current/explicit-locking.html, https://www.sqlite.org/lang_altertable.html, https://dev.mysql.com/doc/refman/8.4/en/innodb-online-ddl-operations.html
