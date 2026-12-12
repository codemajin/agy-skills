# Integration Test Perspective Catalog

A catalog of test perspectives for verifying interactions and data flow when multiple modules,
components, or external systems (DB, APIs, message queues, file storage, etc.) are connected. Each
perspective is structured into **Purpose / Focus Points / Verification Approach / Input Design &
Expected Output Examples**.

Integration tests target risks hidden by unit-test mocking: specification interpretation mismatches,
weak resilience to communication failures, and data corruption under concurrent execution.

## Contents

1. Interface Consistency
2. Data Integrity
3. Error Handling & Recovery (Retry / Fallback / Rollback)
4. Execution Order & Timing (Locking / Race Conditions / Idempotency)
5. Cross-System Boundary Values
6. Combinatorial Testing (Pairwise / Orthogonal Array)
7. Contract & Schema Compatibility (Contract Testing)
8. Partial Failure & Circuit Breaker
9. Timeout Hierarchy
10. AuthN / AuthZ Boundaries
11. Cache Consistency
12. Transaction Boundaries & Rollback

---

## 1. Interface Consistency

**Purpose**: Verify that the specification of data exchanged between modules or systems matches on
both the sender and receiver sides.

**Focus Points**:
- Parameter types, digit counts, precision, and formats (date formats, stringified numbers, JSON
  key names, `snake_case` vs. `camelCase`).
- Missing required fields; behavior when unexpected/undefined parameters arrive (ignore / error /
  default).
- Distinction between `null` and an omitted key; distinction between empty string and `null`.
- Unexpected enum members; field additions/removals across API versions.
- Unit mismatches (seconds vs. milliseconds, dollars vs. cents, meters vs. centimeters).

**Verification Approach**:
- Starting from a valid request/response payload, vary one field at a time: change type, omit
  required field, add extra field.
- Pin key names, types, and formats of receiver-generated responses in expected outputs as well.

**Input Design & Expected Output Examples**:
- Input design: Request body omits required field `user_id`
- Expected output: HTTP 400, error body `{"error": "user_id is required"}`, no DB changes
- Input design: Send `amount` as string `"1000"` instead of a number
- Expected output: HTTP 200 with `amount=1000` persisted if spec coerces types, or HTTP 400 if strict
  (state which the spec requires)

---

## 2. Data Integrity

**Purpose**: Verify that data is not corrupted, lost, or duplicated as it flows across boundaries.

**Focus Points**:
- Encoding across DB write/read cycles: mojibake, Unicode normalization, surrogate pairs (emoji),
  collation differences (case- and accent-insensitivity).
- Overflow and truncation: exceeding column length, numeric precision (`DECIMAL(10,2)` receiving 3
  decimal places), timestamp precision loss (microseconds truncated to seconds).
- Conversion logic: DTO ↔ entity and serialize/deserialize round-trips preserve all data.
- Duplicate insertion (double-processing the same message), referential integrity (child behavior
  when parent is deleted).
- Timezones: store in UTC, display in local time — round-trip without drift.

**Verification Approach**:
- Use a "write then read back" flow and assert exact equality between written and retrieved values.
- Feed boundary values (exact column length / +1, precision limits, max multibyte length).
- Use a real DB or fake (in-memory DB) rather than a mock (mocking defeats this perspective).

**Input Design & Expected Output Examples**:
- Input design: `title` (`VARCHAR(20)`) with a 21-character string containing surrogate pairs
- Expected output: HTTP 400 on save, or spec-defined truncation (specify whether 20 graphemes or 20
  code units); never silently store corrupted characters
- Input design: Save `2026-03-29T01:30:00+09:00` and read it back
- Expected output: Converting retrieved value to `+09:00` matches the input (no loss from UTC
  storage)

---

## 3. Error Handling & Recovery (Retry / Fallback / Rollback)

**Purpose**: Verify resilience and recovery when a downstream dependency fails.

**Focus Points**:
- Downstream 5xx, 4xx, connection refused, DNS failure, TLS error, mid-response disconnect.
- Retries: retryable vs. non-retryable errors (retry 5xx and connection failures; do not retry 4xx),
  max retry count, backoff intervals, total retry timeout cap.
- Fallbacks: returning degraded values (cached data, defaults, empty results) or queueing for
  deferred processing.
- Rollback: when a multi-step flow fails partway, prior changes are undone so no partially committed
  state remains. For compensating transactions (Sagas), verify compensating actions run properly.

**Verification Approach**:
- Configure stubs with scenarios: "fail once, succeed on retry", "fail N times consecutively",
  "timeout every time".
- Include stub call count, final return value/state, and post-rollback DB state in expected outputs.
- Verify retry intervals by pinning/advancing the clock rather than sleeping in real time.

**Input Design & Expected Output Examples**:
- Input design: Payment API stub returns `503` 3 times consecutively; retry config = max 3 retries,
  exponential backoff
- Expected output: stub called 4 times (initial + 3 retries), raises `PaymentFailedError`, order
  stays `PAYMENT_PENDING`, inventory reservation rolled back to original quantity
- Input design: Inventory service stub times out; fallback = cached value
- Expected output: returns last cached inventory count with `degraded=true` flag, 1 warning log
  emitted

---

## 4. Execution Order & Timing (Locking / Race Conditions / Idempotency)

**Purpose**: Verify that out-of-order execution or concurrency does not corrupt data in parallel or
asynchronous flows.

**Focus Points**:
- Concurrent access locking: pessimistic locks (`SELECT ... FOR UPDATE`), optimistic locks (version
  numbers / affected-row checks), lock acquisition failure behavior, deadlock detection and
  resolution.
- Race conditions: another transaction interleaving between balance check and debit, double
  inventory allocation, duplicate sequence generation.
- Idempotency: receiving the same request (same `Idempotency-Key` or message ID) twice applies side
  effects only once. Essential under retries and at-least-once delivery.
- Async queue ordering: messages arriving out of order, last-write-wins vs. first-write-wins,
  discarding stale events.
- At-least-once masquerading as exactly-once: where deduplication actually lives.

**Verification Approach**:
- Set up two concurrent operations and pause one after lock acquisition to reproduce interleaving.
- For idempotency, execute the identical request twice and expect the second call to return the
  stored result with no new side effects.
- For out-of-order delivery, inject events in reverse order and assert the final state.

**Input Design & Expected Output Examples**:
- Input design: Two threads concurrently call `withdraw(80)` on an account with balance 100;
  optimistic lock (`version`)
- Expected output: one succeeds (balance 20), the other hits `OptimisticLockError`, reloads balance,
  and raises `InsufficientFundsError`; final balance is 20 (never negative)
- Input design: Send create request twice with `Idempotency-Key: abc123`
- Expected output: call 1 returns 201 + 1 new record; call 2 returns 200 (or 201) + the same record;
  total records = 1 (no duplicate)

---

## 5. Cross-System Boundary Values

**Purpose**: Verify that extreme payload sizes or collection bounds across system boundaries do not
cause truncation, overflow, or `NullPointerException`.

**Focus Points**:
- Max payload size (request body limit, gRPC message limit) and limit + 1.
- Empty array, 1 item, max items, pagination boundaries (last page, exact multiple of page size,
  total = page size × N).
- Batch processing with 0 items, 1 item, and chunk-size boundaries.
- `null` or empty objects passed across boundaries without triggering NPEs on the receiver.
- Min/max numbers, max string lengths, deeply nested structures.

**Verification Approach**:
- Vary counts and sizes across `0, 1, limit-1, limit, limit+1`.
- For pagination, cover partial last page, exact multiple, and 0 items.
- Expect appropriate limit-exceeded errors (e.g., HTTP 413 Payload Too Large).

**Input Design & Expected Output Examples**:
- Input design: 25 total records, page size 10, request `page=3`
- Expected output: 5 records returned, `has_next=false`, `total=25`
- Input design: request `page=4` (non-existent page)
- Expected output: empty array, HTTP 200 (or 404 — state spec), `has_next=false`

---

## 6. Combinatorial Testing (Pairwise / Orthogonal Array)

**Purpose**: When parameter or state combinations explode, maximize defect detection using a
statistically efficient subset instead of exhaustive enumeration.

**Focus Points**:
- **Pairwise (all-pairs)**: Based on the empirical finding that most defects are triggered by
  interactions of two factors, construct the minimal test set where every pair of values across any
  two parameters appears at least once.
- **Orthogonal array**: Balances each level evenly so main effects are evaluated without bias.
- List factors (parameters) and levels (possible values), excluding impossible combinations
  (constraints).
- Add individual cases for any specific 3+ factor interaction suspected of risk.

**Verification Approach**:
- Include the factor/level table and the reduced pairwise case table in the design document.
- Define expected outputs individually for each case (tools can generate combinations, but humans
  must define expected results).
- Explicitly note that certain higher-order combinations were excluded by reduction.

**Input Design & Expected Output Examples**:
- Factors: Membership (Free / Paid / Enterprise), Payment (Card / Bank / Points), Shipping
  (Standard / Express), Coupon (Yes / No) → 36 total combinations
- Reduced to 9 cases via pairwise. Example: Case 1 = Free × Card × Standard × No → shipping 500,
  discount 0

---

## 7. Contract & Schema Compatibility (Contract Testing)

**Purpose**: Verify that external API or message schemas (structure, types, required fields,
versions) continue to match consumer expectations.

**Focus Points**:
- Response JSON or messages conform to the consumer's expected schema (OpenAPI, JSON Schema,
  Protobuf, Avro).
- Backward compatibility: provider adding new fields does not break the consumer; field removals or
  type changes are detected.
- Required fields, allowed enum values, date/number formats.
- Versioning differences (URL path, headers, media types).

**Verification Approach**:
- Validate actual or stubbed responses against the consumer's expected schema.
- Feed a response with a newly added provider field and verify the consumer ignores it and continues
  operating.
- Feed a response missing a required field and verify a schema validation error is raised.

**Input Design & Expected Output Examples**:
- Input design: Inventory API stub returns contract-compliant `{sku, quantity, updated_at}`
- Expected output: passes schema validation; parsed object has expected types
- Input design: Stub returns `quantity` as string `"12"` instead of a number
- Expected output: raises `ContractViolationError`; integration treated as incompatible and aborted

---

## 8. Partial Failure & Circuit Breaker

**Purpose**: Verify that when one dependency is persistently unhealthy, the overall system is not
dragged down — calls to the unhealthy dependency are temporarily tripped and allowed to recover.

**Focus Points**:
- Circuit breaker state transitions: Closed (normal) → Open (tripped on failure-rate threshold) →
  Half-Open (after cooldown, probe request) → Closed on success / Open on failure.
- Calls while Open fail fast without hitting the downstream dependency.
- Fallback (degraded response) is returned while tripped.
- Automatic recovery back to Closed once downstream health returns.
- Bulkheads (isolating thread/connection pools per dependency so exhausting one does not starve
  others).

**Verification Approach**:
- Trigger consecutive stub failures to trip the breaker to Open, then assert subsequent calls do not
  reach the stub (call count stops increasing).
- Advance the clock to transition to Half-Open, switch the stub to succeed, and verify return to
  Closed.

**Input Design & Expected Output Examples**:
- Input design: Recommendation API stub returns 500 for 10 calls; breaker config = 50% failure
  threshold, 10-call window, 30s Open cooldown
- Expected output: trips Open around call 6; remaining 4 calls skip stub and immediately return
  fallback (empty recommendations); after 30s, next call probes in Half-Open state

---

## 9. Timeout Hierarchy

**Purpose**: In multi-hop calls (API → Service → DB / External API), verify that outer timeouts are
longer than inner timeouts so inner timeouts fire first.

**Focus Points**:
- Timeout settings at every layer (connect timeout, read timeout, overall timeout).
- If an inner timeout exceeds an outer timeout, the outer call aborts while inner work continues
  orphaned (connection leaks, wasted work).
- Whether server-side work continues after a client timeout, risking duplicate execution or
  inconsistency.
- Resource cleanup on timeout (closing connections, releasing locks).

**Verification Approach**:
- Configure inner stub latency just below and just above the inner timeout, asserting which layer's
  timeout fires.
- Verify connections and locks are released after timeout.

**Input Design & Expected Output Examples**:
- Input design: Overall timeout 3s, DB query timeout 1s; DB stub delays 2s
- Expected output: DB query timeout fires at 1s (not overall timeout), raises `QueryTimeoutError`,
  DB connection returned to pool

---

## 10. AuthN / AuthZ Boundaries

**Purpose**: Verify that access to protected resources is allowed or denied strictly according to
authentication and authorization rules.

**Focus Points**:
- Authentication: missing token, expired token, tampered token, another user's token, insufficient
  scopes.
- Authorization: own resource allowed; another user's resource returns 403 (horizontal privilege
  escalation); regular user calling admin API returns 403 (vertical privilege escalation).
- Status code distinction between unauthenticated (401) and unauthorized (403).
- Resource existence hiding (whether accessing another user's resource returns 404 vs. 403).

**Verification Approach**:
- Call the same endpoint with varying token states (none / expired / valid-unprivileged /
  valid-privileged) and assert status code and response body.
- Always include a case where User A's token requests User B's resource ID.

**Input Design & Expected Output Examples**:
- Input design: User A (`id=1`) token requests `GET /users/2/orders`
- Expected output: HTTP 403 (or 404 — state spec), response body leaks zero information about User B
- Input design: Expired token
- Expected output: HTTP 401 with `WWW-Authenticate` header, no DB access

---

## 11. Cache Consistency

**Purpose**: When a cache layer is present, verify it neither serves stale data indefinitely nor
fails to reflect updates.

**Focus Points**:
- Read-your-writes: reading immediately after an update returns the new value (cache invalidation or
  update timing).
- TTL expiration boundaries (just before and just after expiry).
- Cache miss fetching from origin and repopulating cache; thundering herd on concurrent misses (many
  requests hitting origin simultaneously).
- Incomplete invalidation (only some of several related keys are evicted).
- Source of truth when cache and origin diverge.

**Verification Approach**:
- Assert that "read (populate cache) → update → read again" returns the updated value.
- Advance the clock around the TTL boundary to verify cache hit before expiry and origin fetch after
  expiry.

**Input Design & Expected Output Examples**:
- Input design: Fetch profile (caches it) → update `name` → fetch again
- Expected output: second fetch returns updated `name`; 1 origin (DB) read occurs after the update
- Input design: TTL 60s, advance clock 61s after cache population, fetch again
- Expected output: cache miss triggers origin fetch and refreshes cache

---

## 12. Transaction Boundaries & Rollback

**Purpose**: Verify atomicity — multiple writes within a single business operation either all
succeed or are all rolled back.

**Focus Points**:
- Transaction scope: where `BEGIN`, `COMMIT`, and `ROLLBACK` occur.
- Mid-transaction failure (constraint violation, external call failure, application exception) rolls
  back all prior writes.
- Nested transactions and savepoint behavior.
- Recognizing that out-of-transaction side effects (sending email, publishing messages) are not
  rolled back — verify they are emitted only after commit (e.g., Transactional Outbox).
- Isolation level visibility differences (Read Committed vs. Repeatable Read), phantom reads.
- Long-running transactions holding locks and hitting lock timeouts.

**Verification Approach**:
- Force a failure in the later half of multi-table writes and assert that earlier writes are rolled
  back and the DB returns to its pre-operation state.
- Use a spy to verify that post-commit events (emails, queue messages) are not emitted on failure.

**Input Design & Expected Output Examples**:
- Input design: Order creation (`orders` INSERT → `order_items` INSERT → `inventory` UPDATE) fails
  on inventory update due to insufficient-stock constraint violation
- Expected output: `orders` and `order_items` inserts are rolled back, inventory remains at original
  quantity, order confirmation email is not sent
