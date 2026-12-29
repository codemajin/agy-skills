# Idempotency, Optimistic Concurrency, and Rate Limiting

## Contents
1. Making Retries Safe (`Idempotency-Key`)
2. Implementing Idempotency Keys
3. Optimistic Concurrency (`ETag` / `If-Match`)
4. Rate Limiting
5. Timeouts and Retries

## 1. Making Retries Safe (`Idempotency-Key`)

Because `POST` and `PATCH` are not idempotent, retrying after a timeout can duplicate orders or charges. Add retry protection to any operation where duplicate execution is harmful (order creation, payments, inventory changes, outbound messages).

**Standardization status (as of 2026-11)**: The `Idempotency-Key` header is an IETF draft (`draft-ietf-httpapi-idempotency-key-header-08`, 2026-10), not a finalized RFC. Stripe's implementation is the de facto industry standard. When adopting it, document "Follows IETF draft (-08) and Stripe conventions".

| Situation | Response (per draft -07 / -08) |
|---|---|
| Key missing on an operation requiring it | `400` (Problem Details) |
| First time seeing this key | Process normally and persist result |
| Completed key with identical payload | Replay stored response (status + body), including stored error results |
| Same key with different payload | `422` |
| Request with same key still in flight | `409` |

- Status code assignments (`409` vs `422`) changed across draft revisions, so older articles may disagree—always state which draft revision you follow.
- Define key format (e.g., UUID, max 255 characters) and return `400` for malformed keys.
- Define and document retention period (Stripe allows deleting keys after 24 hours).
- Alternative: Enforce a unique constraint on a client-generated secondary key (`client_order_id`) and return the existing resource on collision (Zalando #231).

## 2. Implementing Idempotency Keys

```text
storage_key   = (principal_id, endpoint, Idempotency-Key)   # prevents cross-principal collisions
stored_record = request_hash (canonicalized body + hash), state (PROCESSING / DONE),
                response_status, response_body, created_at, expires_at
```
1. Attempt `INSERT ... state=PROCESSING` under `storage_key` (enforced by a unique constraint) and **commit this transaction immediately**. Making `PROCESSING` visible right away ensures a concurrent duplicate gets `409` instead of blocking on a DB lock inside the business transaction.
2. If a record already exists: return `422` if `request_hash` differs; return `409` if `state == PROCESSING`; replay the stored response if `state == DONE`.
3. Otherwise execute the business logic and **commit the business result and the `DONE` update to the idempotency record in the same transaction**. Splitting them risks a successful business action with no saved record, causing duplicate execution on retry.
4. Validation errors rejected *before* business execution (`400` / `422`) should not be persisted—delete the `PROCESSING` record so the client can fix and retry (matching Stripe). Errors produced *by* business execution (e.g., `409` out of stock) are the outcome of that request, so store them as `DONE` and replay them on retry.
5. Define recovery for stuck `PROCESSING` records left behind by crashed processes (e.g., allow re-execution after a lease timeout).

- Including the authenticated principal in `storage_key` prevents one caller from guessing a key and reading another caller's stored response (draft security consideration).
- Layering: header parsing and response replay belong in middleware/handler; persistence belongs in a repository (infrastructure); transaction boundaries align with the use case's Unit of Work (see `layering.md`).

## 3. Optimistic Concurrency (`ETag` / `If-Match`)

When multiple clients update the same resource concurrently, the last writer silently overwrites earlier changes (lost update).

```http
GET /v1/orders/ord_123
HTTP/1.1 200 OK
ETag: "3f9a1c"

PATCH /v1/orders/ord_123
If-Match: "3f9a1c"
Content-Type: application/merge-patch+json
{"note": "leave at door"}

HTTP/1.1 412 Precondition Failed        # someone else updated it first
```
- Derive `ETag` from a representation hash or version number. Perform the check atomically via a conditional DB update (`UPDATE ... WHERE id=? AND version=?`; 0 affected rows -> `412`). Read-then-compare-then-write races.
- Use `If-None-Match: *` for "create only if it does not exist" (returns `412` if it exists).
- Return `304 Not Modified` on `GET` when `If-None-Match` matches (saves bandwidth).
- If `If-Match` is mandatory for updates, return `428 Precondition Required` when omitted (RFC 6585).

## 4. Rate Limiting

**Finalized standard**: Return `429 Too Many Requests` (RFC 6585) with `Retry-After` (seconds or HTTP-date).

**Draft portion (as of 2026-11)**: `RateLimit-Policy` and `RateLimit` headers (`draft-ietf-httpapi-ratelimit-headers-11`, not an RFC). If included, treat them as informational and document their draft status:
```http
RateLimit-Policy: "default";q=100;w=60
RateLimit: "default";r=0;t=30
Retry-After: 30
```
- `q` = quota, `w` = window (seconds), `r` = remaining, `t` = seconds until reset (relative duration, not a timestamp). If both `Retry-After` and `RateLimit` are present, `Retry-After` takes precedence.
- Common `X-RateLimit-Limit / Remaining / Reset` headers and older `RateLimit-Limit` draft formats differ from the current draft. Keep them if an existing API already uses them.

**Design Guidelines**
- Choose the quota key: per principal, per API key, per IP (unauthenticated), or per tenant.
- Assign separate, stricter quotas to sensitive operations: login, OTP verification, password reset, SMS/email sending, payments (OWASP API4 / API6).
- Weight expensive operations (search, exports, GraphQL query cost) rather than counting all requests equally.
- Headers only invite client cooperation; always enforce limits server-side (gateway or application).
- Decide whether `401` / `403` responses count against quotas (counting them can leak another user's activity).
- Document that clients should add jitter to retries so they do not stampede at reset time.

## 5. Timeouts and Retries

- Set timeouts on all outbound server calls (unbounded waits exhaust resources).
- Only retry idempotent methods or requests carrying an `Idempotency-Key`. Document exponential backoff + jitter, maximum retry count, and honoring `Retry-After`.
- Retryable statuses: `408`, `429`, `502`, `503`, `504`, and connection errors. Most `4xx` responses will not succeed on retry.

## References
- `draft-ietf-httpapi-idempotency-key-header`: https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/
- Stripe Idempotent requests: https://docs.stripe.com/api/idempotent_requests
- `draft-ietf-httpapi-ratelimit-headers`: https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/
- RFC 6585 (428, 429): https://www.rfc-editor.org/rfc/rfc6585
- RFC 9110 §13 (Conditional Requests): https://www.rfc-editor.org/rfc/rfc9110.html
- Azure REST API Guidelines (ETag, Repeatability): https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md
- Zalando (#229-231, #153): https://opensource.zalando.com/restful-api-guidelines/
