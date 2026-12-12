# Chapter 7: Transactions and Concurrency

## Contents
- Read-modify-write decision table
- Item 38 Short transactions / 39 Choosing a pattern / 40 Retries / 41 Consistent lock order / 42 Upserts / 43 `SKIP LOCKED` / 44 Timeouts / 45 `RETURNING`
- Retry template and idempotency-key template

## Read-Modify-Write Decision Table (Item 39)
| Scenario | Pattern | Example |
|---|---|---|
| Conditionally increment/decrement a counter on one row (inventory, balance, quota) | Conditional atomic `UPDATE`; check affected row count | `UPDATE ... SET stock = stock - $1 WHERE id = $2 AND stock >= $1 RETURNING stock` |
| App must inspect read values before deciding how to write (e.g., state-transition validation) | `SELECT ... FOR UPDATE` to lock row, then `UPDATE` | Check order status before canceling |
| Multi-row or cross-table invariant ("at least 1 doctor on call") | `SERIALIZABLE` + retry on `40001` | Two doctors going off-call simultaneously (write skew) |
| Insert if missing, update if present | `INSERT ... ON CONFLICT` | Daily rollup counters, idempotency keys |
| Multiple workers claiming one job each | `FOR UPDATE SKIP LOCKED` | Job queue |
| Duplicate request submission (order placement, payment) | `INSERT ... ON CONFLICT DO NOTHING RETURNING id` on a `UNIQUE` idempotency key; if 0 rows, re-read existing row and return its result | See "Idempotency-Key Template" below |
| Optimistic concurrent-edit detection (UI form save) | Version column: `UPDATE ... WHERE id = $1 AND version = $2`; 0 rows = conflict | Form submission |

## Item 38: Keep Transactions Short with No External Calls
- **Rule**: Never call external APIs, send emails, wait for user input, or run heavy computations inside a database transaction. Do only the required reads/writes and commit. Trigger external notifications after commit or write to an outbox table in the same transaction for a separate worker to dispatch.
- **Why**: Open transactions hold locks and block other sessions. In PostgreSQL, long transactions prevent `VACUUM` from reclaiming dead tuples, causing bloat. "it is a bad idea for applications to hold transactions open for long periods of time (e.g., while waiting for user input)." Rolling back after an external call leaves orphaned external side effects.
- Safeguard: `idle_in_transaction_session_timeout` (Item 44).
- **Application connections**: DB-API drivers (`psycopg`, `mysqlclient`, etc.) default to `autocommit=False`, so the first `SELECT` opens a transaction that stays open until `commit` or `rollback`. Sharing one module-global connection causes `idle in transaction` leaks even on read-only paths, and a single error leaves all subsequent calls failing with `current transaction is aborted`. Check out connections per operation from a pool (`psycopg_pool`, etc.) and scope transactions with `with` blocks. For read-only paths, use `autocommit=True` or `READ ONLY` transactions.
- Sources: https://www.postgresql.org/docs/18/explicit-locking.html, https://www.postgresql.org/docs/18/runtime-config-client.html

## Item 39: Choose the Right Read-Modify-Write Pattern
- **Rule**: Never do "SELECT → compute in app → UPDATE" under default `READ COMMITTED`. Pick the right pattern from the decision table above.
- **Why**: `READ COMMITTED` takes a snapshot per statement. Two transactions both reading `stock = 5` and subtracting `3` both write `2` (lost update) or drive stock negative.
```sql
-- Bad
SELECT stock FROM products WHERE id = $1;          -- 5
-- (app computes 5 - 3 = 2)
UPDATE products SET stock = 2 WHERE id = $1;

-- Good: conditional atomic UPDATE (single statement re-evaluates WHERE after waiting on row lock)
UPDATE products SET stock = stock - $2
WHERE id = $1 AND stock >= $2
RETURNING stock;                                   -- 0 rows = insufficient stock

-- Good: FOR UPDATE when app logic must inspect the row first
BEGIN;
SELECT status FROM orders WHERE id = $1 FOR UPDATE;
-- (app validates transition)
UPDATE orders SET status = 'cancelled' WHERE id = $1;
COMMIT;
```
- Keep a DB constraint (`CHECK (stock >= 0)`) as a last line of defense (`effective-rdb`).
- **Isolation levels (PG)**: Default is `READ COMMITTED`. `REPEATABLE READ` provides snapshot isolation (also preventing phantoms in PG). `SERIALIZABLE` prevents serialization anomalies as well. Both RR and `SERIALIZABLE` can raise `40001` and require retries (Item 40). Under `SERIALIZABLE`, mark read-only transactions `READ ONLY`, bound concurrency, and drop redundant `FOR UPDATE` where `SERIALIZABLE` already protects the invariant.
- **Dialects**: MySQL InnoDB defaults to `REPEATABLE READ`, but updates perform locking reads on current data. SQL Server defaults to `READ COMMITTED` (behavior changes under RCSI; 2025's Optimized Locking alters lock acquisition). Conditional atomic `UPDATE` is the most portable first choice across dialects.
- Source: https://www.postgresql.org/docs/18/transaction-iso.html

## Item 40: Retry the Entire Transaction on 40001 and 40P01
- **Rule**: On serialization failure (SQLSTATE `40001`) or deadlock (`40P01`), abort and retry the entire transaction from the beginning—not just the failing statement. Cap retry attempts and use exponential backoff with jitter. Keep transaction bodies free of external side effects so retries are safe.
- **Why**: "it should abort the current transaction and retry the whole transaction from the beginning." Values read during the failed attempt are stale and must be re-read.
- `lock_timeout` failures (`55P03` `lock_not_available`) may also be retried with a cap when fail-fast locking is intentional. Do not blindly retry `statement_timeout` (`57014` `query_canceled`)—the query itself is likely too slow.
- Treat MySQL deadlocks (error `1213`, SQLSTATE `40001`) and lock wait timeouts (`1205`) the same way.
- Sources: https://www.postgresql.org/docs/18/transaction-iso.html, https://www.postgresql.org/docs/18/explicit-locking.html

## Item 41: Acquire Locks in a Consistent Order
- **Rule**: Every transaction locking multiple rows or tables must acquire locks in the same deterministic order (e.g., ascending primary key), taking the strongest needed lock first.
- **Why**: "The best defense against deadlocks is generally to avoid them by being certain that all applications using a database acquire locks on multiple objects in a consistent order." Locking A→B in one transaction and B→A in another causes deadlocks.
```sql
-- Transfer: lock both accounts in ascending ID order
SELECT id, balance FROM accounts WHERE id IN ($1, $2) ORDER BY id FOR UPDATE;
```
- Ordering keys in bulk `UPDATE`s also reduces deadlocks between concurrent batches.
- Advisory locks: session-level locks survive `ROLLBACK`. Never write `SELECT pg_advisory_lock(id) FROM foo WHERE id > 12345 LIMIT 100` (no guarantee `LIMIT` runs before locking)—filter in a subquery first.
- Source: https://www.postgresql.org/docs/18/explicit-locking.html

## Item 42: Use INSERT ... ON CONFLICT for Upserts
- **Rule**: Express "insert if missing, update if present" with `INSERT ... ON CONFLICT (cols) DO UPDATE` / `DO NOTHING` backed by a unique constraint—never a two-step `SELECT` then `INSERT`.
- **Why**: Another transaction can insert between `SELECT` and `INSERT`, causing a unique violation or duplicate. `ON CONFLICT` atomically switches to `UPDATE` on collision. By contrast, `MERGE` (PG15+) follows normal isolation rules under concurrency and can still hit unique violations in the `INSERT` branch (PG docs explicitly recommend considering `ON CONFLICT` instead).
```sql
INSERT INTO daily_stats (day, page_id, views)
VALUES ($1, $2, 1)
ON CONFLICT (day, page_id) DO UPDATE SET views = daily_stats.views + EXCLUDED.views
RETURNING views;
```
- **Caveats**: `ON CONFLICT` handles only unique and exclusion constraints (not `CHECK`, `NOT NULL`, or FK errors). Duplicate keys within a single `VALUES` list raise "command cannot affect row a second time"—deduplicate first. `DO NOTHING` returns no row in `RETURNING` on conflict (PG19 is slated to add `DO SELECT`).
- **When to use `MERGE`**: Batches with no concurrent inserts for the same keys, or operations holding a table lock. Ensure each target row matches at most one source row (Item 56).
- **Dialects**: MySQL uses `INSERT ... ON DUPLICATE KEY UPDATE` (note: fires on *any* unique index). SQLite supports `ON CONFLICT` (3.24+). SQL Server uses `MERGE ... WITH (HOLDLOCK)` or `UPDATE`-then-`INSERT` catching unique violations.
- Sources: https://www.postgresql.org/docs/18/sql-merge.html, https://pganalyze.com/blog/5mins-postgres-15-merge-vs-insert-on-conflict

## Item 43: Use FOR UPDATE SKIP LOCKED for Queues
- **Rule**: When multiple workers claim jobs from a table, use `FOR UPDATE SKIP LOCKED` to skip rows locked by other workers. Never use it for general reads or reporting.
- **Why**: "Skipping locked rows provides an inconsistent view of the data, so this is not suitable for general purpose work, but can be used to avoid lock contention with multiple consumers accessing a queue-like table."
```sql
-- Claim and mark running in a single short transaction
WITH next AS (
  SELECT id FROM jobs
  WHERE status = 'pending' AND run_at <= now()
  ORDER BY run_at, id
  LIMIT 10
  FOR UPDATE SKIP LOCKED
)
UPDATE jobs j SET status = 'running', locked_at = now(), attempts = attempts + 1
FROM next WHERE j.id = next.id
RETURNING j.id, j.payload;
-- After processing: mark 'done' on success, or return to 'pending' with delayed run_at on failure
-- Also run a reaper job returning stale 'running' rows (crashed workers) to 'pending'
```
- **Required columns**: Lease-based queues need a claim timestamp (`locked_at`) and an attempt counter (`attempts`, doubling as a fencing token). If missing from the user's schema, state them as verification DDL assumptions (Step 1 of `SKILL.md`).
- **Leases and fencing**: When a reaper returns a stale `'running'` row to `'pending'`, a slow original worker might wake up and try to write completion. Guard completion/failure `UPDATE`s with `WHERE id = $1 AND status = 'running' AND attempts = $2`; 0 updated rows means the lease expired. Set lease duration well above max processing time. Because external side effects (e.g., shipping APIs) may run at-least-once, pass idempotency keys to external services too.
- Holding a transaction open for the entire job duration is viable only for very short jobs where worker crash = rollback is desired; for longer jobs, commit the status transition as above.
- A partial index `ON jobs (run_at, id) WHERE status = 'pending'` accelerates claiming (use a literal predicate in the query; Item 22).
- Paired with `LIMIT`, PostgreSQL stops locking once the requested number of unlocked rows is found (note rows skipped by `OFFSET` *are* locked).
- **Dialects**: MySQL 8.0+ and Oracle support `SKIP LOCKED`. SQL Server uses `WITH (READPAST, UPDLOCK, ROWLOCK)`. SQLite serializes writes, so it is unnecessary.
- Source: https://www.postgresql.org/docs/18/sql-select.html

## Item 44: Set Timeouts per Role or Transaction
- **Rule**: Set `statement_timeout` and `idle_in_transaction_session_timeout` on application roles, and set a short `SET LOCAL lock_timeout` inside lock-acquiring transactions (DDL, `FOR UPDATE`, batches). Never set them globally in `postgresql.conf`.
- **Why**: All default to `0` (disabled). "Setting statement_timeout in postgresql.conf is not recommended because it would affect all sessions" (same for `lock_timeout` and `transaction_timeout`). `lock_timeout` must be shorter than `statement_timeout` to have effect.
```sql
ALTER ROLE app_rw SET statement_timeout = '15s';
ALTER ROLE app_rw SET idle_in_transaction_session_timeout = '60s';
BEGIN;
SET LOCAL lock_timeout = '2s';
SELECT ... FOR UPDATE;
COMMIT;
```
- `transaction_timeout` (PG17+) caps total transaction duration. Avoid `idle_session_timeout` behind connection poolers (poolers may not tolerate unexpected backend disconnects).
- When a timeout fires, either retry with a cap or return an error—never retry infinitely.
- **Dialects**: MySQL has `max_execution_time` (`SELECT` only, milliseconds) and `innodb_lock_wait_timeout` (seconds). SQL Server uses `SET LOCK_TIMEOUT` plus client command timeouts.
- Source: https://www.postgresql.org/docs/18/runtime-config-client.html

## Item 45: Use RETURNING to Avoid Follow-Up Reads
- **Rule**: Do not run a separate `SELECT` after `INSERT`/`UPDATE`/`DELETE` to fetch the modified row; use `RETURNING`.
- **Why**: Eliminates a round-trip and avoids races where another transaction modifies the row between write and read.
```sql
-- PG18: before and after values
UPDATE accounts SET balance = balance - $2 WHERE id = $1 AND balance >= $2
RETURNING old.balance AS before, new.balance AS after;
-- MERGE (PG17+)
MERGE INTO stock s USING (VALUES ($1::bigint, $2::int)) AS v(id, delta) ON s.id = v.id
WHEN MATCHED THEN UPDATE SET qty = s.qty + v.delta
WHEN NOT MATCHED THEN INSERT (id, qty) VALUES (v.id, v.delta)
RETURNING merge_action(), s.id, s.qty;
```
- **Dialects**: SQLite 3.35+ (output order is unspecified; disallowed in triggers). SQL Server uses `OUTPUT inserted.*, deleted.*`. MySQL lacks `RETURNING` (use `LAST_INSERT_ID()` and affected row counts).
- Sources: https://www.postgresql.org/docs/18/release-18.html, https://www.postgresql.org/docs/18/sql-merge.html, https://www.sqlite.org/lang_returning.html

## Retry Template (Python + psycopg 3)
```python
import random, time
import psycopg
from psycopg import errors

# 40001, 40P01; also add errors.LockNotAvailable (55P03) if retrying lock_timeout is intended (Item 40)
RETRYABLE = (errors.SerializationFailure, errors.DeadlockDetected)

def run_in_tx(conn: psycopg.Connection, fn, *, attempts: int = 5):
    for i in range(attempts):
        try:
            with conn.transaction():        # BEGIN ... COMMIT (ROLLBACK on exception)
                return fn(conn)             # start from fresh reads; no external side effects inside
        except RETRYABLE:
            if i == attempts - 1:
                raise
            time.sleep(min(2 ** i * 0.05, 1.0) * random.uniform(0.5, 1.5))
```
With a connection pool, configure `ConnectionPool(conninfo, kwargs={"autocommit": True})` and borrow per call via `with pool.connection() as conn: run_in_tx(conn, fn)`.
`psycopg` 3 defaults to `autocommit=False`: calling `execute` outside `conn.transaction()` opens an implicit transaction that lingers (`idle in transaction`) until commit. Setting `autocommit=True` and demarcating every transaction with `conn.transaction()` prevents this cleanly.
For `SERIALIZABLE`, run `SET TRANSACTION ISOLATION LEVEL SERIALIZABLE` at the start of the transaction (or on the connection). Verify exact exception class names in `psycopg.errors` documentation.

## Idempotency-Key Template (Preventing Duplicate Submissions & Stock Allocation)
```sql
-- Execute inside a single transaction (READ COMMITTED)
INSERT INTO orders (idempotency_key, product_id, qty, status)
VALUES ($1, $2, $3, 'pending')
ON CONFLICT (idempotency_key) DO NOTHING
RETURNING id;
-- 0 rows = duplicate submission. Read the prior order and return its result
-- (ON CONFLICT waits for the prior transaction to commit, so the next statement sees it under READ COMMITTED)
SELECT id, product_id, qty, status FROM orders WHERE idempotency_key = $1;
-- Allocate stock only when 1 row was inserted
UPDATE products SET stock = stock - $3 WHERE id = $2 AND stock >= $3 RETURNING stock;
-- Update order status based on result and enqueue the shipping job in the same transaction (all-or-nothing)
```
- If the same idempotency key arrives with different payload parameters (product/qty), reject it as a client error rather than treating it as a duplicate retry (compare against the re-read row).
- Decisions to document (suggested defaults): persist insufficient-stock orders as `rejected` (so retries return the same `rejected` result, and a fresh attempt uses a new key); do not retry FK violations (`23503`) for nonexistent `product_id`—return a client error; if the follow-up `SELECT` after conflict returns 0 rows, the prior transaction rolled back, so retry the whole transaction.
- Note `DO NOTHING` does not emit the existing row via `RETURNING` (PG19 is slated to add `DO SELECT`, as of RC).
