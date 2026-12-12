# Collections, Search, Long-Running Operations, and Bulk

## Contents
1. Pagination
2. Filtering, Sorting, and Field Selection
3. Long-Running Operations (LRO)
4. Bulk Operations

## 1. Pagination

**Add pagination to list endpoints from day one.** Retrofitting pagination later is a breaking change: clients expecting the full dataset silently process only a partial result (Google AIP-158 / 180, Azure).

### Default: Cursor-Based Pagination
```http
GET /v1/orders?page_size=50&page_token=eyJrIjoiMjAyNi0xMS0wNVQwOTozMDowMFoiLCJpZCI6Im9yZF8xMjMifQ
```
```json
{
  "items": [ { "id": "ord_123", "status": "PAID" } ],
  "next_page_token": "eyJrIjoi..."
}
```
- Tokens are opaque values. Clients must not parse or construct them. If tampering with token contents (last sort key + ID) is a risk, sign or encrypt the token.
- On the final page, either omit `next_page_token` or return an empty string—document which (Azure omits `nextLink` rather than returning `null`).
- Define and document a default `page_size` (e.g., 20) and a maximum (e.g., 100). Standardize whether exceeding the max clamps to the max or returns `400`. Missing upper bounds violate OWASP API4 (Unrestricted Resource Consumption).
- Require subsequent requests using a `page_token` to keep the same filter and sort parameters as the initial request; return `400` if they differ.
- Avoid returning `total_count` by default. `COUNT(*)` is expensive on large tables and inaccurate while data changes. If needed, provide a separate endpoint or an estimate (Zalando #254, Azure).
- Implement using keyset pagination (`WHERE (created_at, id) < (:k, :id) ORDER BY created_at DESC, id DESC LIMIT :n+1`) for consistent speed on deep pages and resilience against duplicates/skips during concurrent inserts. Always include a unique tie-breaker column (`id`) in the sort order.

### When Offset Pagination Fits
Admin dashboards needing direct page-number jumps over small, slowly changing datasets. Always enforce an upper bound on `offset` as well (deep `OFFSET` scans are expensive in databases).

### Link Format
`Link: <https://api.example.com/v1/orders?page_token=...>; rel="next"` (RFC 8288) or a `next` URL field in the body are also valid. Match existing API conventions.

## 2. Filtering, Sorting, and Field Selection

- Define allowed filter fields and operators and validate against an allowlist (`?status=PAID&created_after=2026-11-01T00:00:00Z`).
- Validate sort keys against an allowlist (`?order_by=created_at desc`). Passing arbitrary column names to `ORDER BY` risks SQL injection and unindexed full-table sorts.
- Always apply filters *within* the caller's authorization scope. Include owner/tenant predicates in repository queries; never trust a client-supplied `owner_id`.
- For large or complex filter criteria, use `QUERY` or `POST :search` (see `http-and-resources.md` Section 5).
- Field selection (`?fields=id,status`) saves bandwidth, but must never allow selecting fields hidden by authorization (API3).

## 3. Long-Running Operations (LRO)

Make operations asynchronous if p99 latency exceeds 1 second or if they wait on external systems (Azure guideline).

```http
POST /v1/reports
Idempotency-Key: 8e03978e-40d5-43e8-bc93-6894a57f9324

HTTP/1.1 202 Accepted
Location: /v1/report-operations/op_9f2
Retry-After: 5
```
```http
GET /v1/report-operations/op_9f2

HTTP/1.1 200 OK
{
  "id": "op_9f2",
  "status": "RUNNING",          // NOT_STARTED / RUNNING / SUCCEEDED / FAILED / CANCELED
  "created_at": "2026-11-05T09:30:00Z",
  "result": null,               // result or link to created resource when SUCCEEDED
  "error": null                 // Problem Details when FAILED
}
```
- Return the status monitor URL in `Location` (or Azure's `Operation-Location`). Include `Retry-After` while the operation is still running.
- Once an endpoint is designated `202`, always return `202` even when it finishes quickly (avoid forcing clients to branch between `200` and `202`).
- Enforce object-level authorization on the status monitor so callers cannot read other users' operation results by ID.
- Retain completed operation results for a documented period (e.g., at least 24 hours).
- When enqueuing work, persist operation state and enqueue atomically (transactional outbox pattern).
- Use webhooks when push notification on completion is needed (see `webhooks-and-protocols.md`).

## 4. Bulk Operations

- Enforce a maximum item count per request (API4).
- If partial success is possible, return `207 Multi-Status` or `200` with per-item results (Zalando requires `207`). In either case, include each item's outcome and error (Problem Details).
- Document clearly whether the bulk operation is atomic (all-or-nothing) or allows partial success.
- Enforce object-level authorization on *every* item in the batch (verify no item belongs to another user/tenant).

## References
- Google AIP-158 (Pagination) / AIP-180 (Backwards Compatibility): https://google.aip.dev/158, https://google.aip.dev/180
- Zalando RESTful API Guidelines (#159-161, #248, #254, #152, #253): https://opensource.zalando.com/restful-api-guidelines/
- Azure REST API Guidelines (Pagination, LRO): https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md
- OWASP API4:2023: https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption
- RFC 8288 (Web Linking): https://www.rfc-editor.org/rfc/rfc8288
