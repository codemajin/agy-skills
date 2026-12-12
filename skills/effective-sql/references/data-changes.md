# Chapter 9: Safe Data Changes

## Contents
- Item 54 Verify counts before executing / 55 Chunk large updates & deletes / 56 DML in CTEs & `MERGE`

Safety Gate: Never execute DML against production or shared databases yourself. Provide procedures and scripts for the user to run. For schema changes involving backfills, follow `effective-rdb`'s `references/migrations.md`.

## Item 54: Verify Row Counts and Wrap One-Off UPDATE/DELETE in a Transaction
- **Rule**: For manual or one-off `UPDATE`/`DELETE`: (1) run a `SELECT` with the exact same `WHERE` clause to inspect the count and sample rows, (2) execute inside a transaction, and (3) confirm the affected row count matches step (1) before `COMMIT`. For any `UPDATE`/`DELETE` in application code lacking a `WHERE` clause, verify whether touching every row is truly intended.
```sql
SELECT count(*) FROM sessions WHERE expires_at < now() - interval '30 days';   -- e.g. 12,345
BEGIN;
DELETE FROM sessions WHERE expires_at < now() - interval '30 days';            -- verify DELETE 12345
-- If unexpected: ROLLBACK;
COMMIT;
```
- **Why**: A mistyped `WHERE` (missing condition or broken join) is irreversible once committed, and autocommit clients commit every statement immediately.
- Decide with the user whether to take a backup (or stage target rows via `CREATE TABLE ... AS SELECT`) before running.

## Item 55: Chunk Large Updates and Deletes
- **Rule**: Never run an `UPDATE`/`DELETE` affecting hundreds of thousands of rows in a single statement/transaction. Commit in batches of a few thousand rows using primary-key ranges or selecting "still unprocessed" rows with `LIMIT`, so the job is resumable. For recurring purges of old data, partition the table and `DROP`/`DETACH` partitions (design in `effective-rdb`).
- **Why**: One giant transaction holds row locks for a long time, blocks concurrent traffic, spikes WAL volume and replication lag, causes PostgreSQL bloat and `VACUUM` pressure, and rolls back everything on failure.
```sql
-- PG: UPDATE/DELETE has no LIMIT -> select keys in a CTE and join; loop until 0 rows affected
WITH batch AS (
  SELECT id FROM events
  WHERE created_at < $1
  ORDER BY id
  LIMIT 5000
)
DELETE FROM events e USING batch b WHERE e.id = b.id;

-- Backfill: filter excludes already-processed rows so it is resumable/idempotent
WITH batch AS (
  SELECT id FROM users WHERE email_normalized IS NULL ORDER BY id LIMIT 5000
)
UPDATE users u SET email_normalized = lower(u.email) FROM batch b WHERE u.id = b.id;
```
```sql
-- MySQL: single-table DELETE supports ORDER BY and LIMIT; loop until rows affected < LIMIT
DELETE FROM events WHERE created_at < ? ORDER BY id LIMIT 5000;
```
```sql
-- MySQL multi-table DELETE (JOIN) does not allow ORDER BY or LIMIT -> chunk by parent PK range
-- Advance @lo from 0 by STEP with @hi = @lo + STEP; fix @cutoff once at start for all batches
DELETE e FROM order_events e
JOIN orders o ON e.order_id = o.id
WHERE o.id > @lo AND o.id <= @hi
  AND o.status = 'archived'
  AND e.created_at < @cutoff;
```
```bash
# MySQL batch loop example (pass credentials via mysql_config_editor login-path, never hardcoded)
lo=${START:-0}; step=1000; max=$(mysql --login-path=ops -N -e "SELECT max(id) FROM shop.orders")
while [ "$lo" -lt "$max" ]; do
  hi=$((lo + step))
  mysql --login-path=ops shop -e "SET SESSION innodb_lock_wait_timeout = 5;
    DELETE e FROM order_events e JOIN orders o ON e.order_id = o.id
    WHERE o.id > $lo AND o.id <= $hi AND o.status = 'archived' AND e.created_at < '$CUTOFF';" || exit 1
  echo "done up to $hi"; lo=$hi; sleep 0.2
done
```
(`$lo` and `$hi` are script-computed integers and `$CUTOFF` is an operator-supplied fixed timestamp, not untrusted input; use bind parameters for any external input.)
- Pause briefly (tens to hundreds of milliseconds) between batches and monitor replica lag. Ensure the `ORDER BY` column is indexed, or every batch will sort the whole table.
- On concurrently written tables, you may add `FOR UPDATE SKIP LOCKED` to the CTE to avoid lock contention, then run a final pass without `LIMIT` or `SKIP LOCKED` to catch any skipped rows.
- When deleting the majority of rows from a large InnoDB table, an alternative is copying retained rows into a new table via `INSERT ... SELECT` and swapping with `RENAME TABLE` (MySQL manual). Note `TRUNCATE` is not transactional.
- Sources: https://www.crunchydata.com/blog/simulating-update-or-delete-with-limit-in-postgres-ctes-to-the-rescue, https://dev.mysql.com/doc/refman/8.4/en/delete.html

## Item 56: Understand DML in CTEs and MERGE Source Uniqueness
- **Rule**: Remember that `INSERT`/`UPDATE`/`DELETE` inside a `WITH` clause share the same snapshot as the main query and cannot see each other's table modifications. Never update the same row twice in one statement. Ensure a `MERGE` source produces at most one source row per target row (pre-aggregate or `DISTINCT ON`).
- **Why**: PostgreSQL docs: data-modifying CTEs are "executed exactly once, and always to completion" and "All the statements are executed with the same snapshot ... so they cannot 'see' one another's effects on the target tables." The main query can observe changes only through `RETURNING`. Updating the same row twice yields unpredictable results. In `MERGE`, multiple source rows matching one target row cause a unique violation (for `INSERT`) or a cardinality violation error (for `UPDATE`/`DELETE`).
```sql
-- Move rows: capture deleted rows via RETURNING and insert them (single snapshot)
WITH moved AS (
  DELETE FROM events WHERE created_at < $1 RETURNING *
)
INSERT INTO events_archive SELECT * FROM moved;

-- Pre-aggregate the MERGE source
MERGE INTO inventory i
USING (SELECT sku, sum(delta) AS delta FROM stock_moves WHERE batch_id = $1 GROUP BY sku) m
ON i.sku = m.sku
WHEN MATCHED THEN UPDATE SET qty = i.qty + m.delta
WHEN NOT MATCHED THEN INSERT (sku, qty) VALUES (m.sku, m.delta);
```
- For large row moves, combine the `moved` CTE pattern with Item 55 chunking (`WHERE id IN (SELECT id ... LIMIT n)`).
- Sources: https://www.postgresql.org/docs/18/queries-with.html, https://www.postgresql.org/docs/18/sql-merge.html
