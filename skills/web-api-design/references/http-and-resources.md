# Resources, URLs, and Methods

## Contents
1. Method Properties
2. URLs and Naming
3. Standard Method Mapping
4. Custom Operations
5. Search: GET / QUERY / POST
6. Data Formats

## 1. Method Properties (RFC 9110 §9.2)

| Method | Safe | Idempotent | Use Case |
|---|---|---|---|
| `GET` / `HEAD` | Yes | Yes | Retrieval |
| `OPTIONS` | Yes | Yes | Supported method discovery, CORS preflight |
| `PUT` | No | Yes | Create or full replacement at a client-chosen URI |
| `DELETE` | No | Yes | Deletion. Repeating may return `404` or `204`; document which |
| `POST` | No | No | Server-assigned URI creation, custom operations |
| `PATCH` | No | No | Partial update (JSON Merge Patch `application/merge-patch+json` is easiest to use) |
| `QUERY` | Yes | Yes | Search with criteria in the request body (RFC 10008, 2026-06) |

- Idempotent methods may be retried automatically by clients and proxies on network failure. Verify that `PUT` and `DELETE` implementations are genuinely idempotent (repeating does not stack side effects).
- To make `POST` / `PATCH` safely retryable, use `Idempotency-Key` (see `reliability.md`).
- Never give `GET` side effects (vulnerable to crawlers, prefetching, and CSRF).
- Use `POST` when the server assigns the ID; use `PUT` when the client chooses the ID (RFC 9110 §9.3.4).

## 2. URLs and Naming

- Resource names are plural nouns: `/orders`, `/orders/{order_id}`, `/orders/{order_id}/items`.
- Do not put verbs in URLs (`/getOrders`, `/createOrder` are invalid; custom operations are the exception).
- Path segments use `kebab-case` (`/shipping-addresses`). Avoid trailing slashes and empty segments.
- Keep nesting to 2–3 levels maximum. If deeper, promote child resources to top level and filter by parent ID (`/items?order_id=...`).
- Treat IDs as opaque strings (UUID, ULID, etc.). Sequential integers are easy to guess, though unguessable IDs are never a substitute for authorization.
  Even if an existing DB uses sequential integers, typing the ID as a string in the API lets you change the format later (decide before publishing; changing types after release is breaking). If exposing sequential IDs, verify whether revealing record counts and creation rates is acceptable.
- **Follow existing conventions** for JSON property and query parameter naming. For greenfield APIs with no precedent, pick either `snake_case` (Zalando) or `camelCase` (Google JSON) based on primary consumers' ecosystems, and never mix them.
- Always use a JSON object at the top level (never return a raw array), so metadata or pagination fields can be added later (Zalando #110).

## 3. Standard Method Mapping

| Operation | Method & Path | Success | Common Errors |
|---|---|---|---|
| Get | `GET /orders/{id}` | `200` (with `ETag`) | `404` (does not exist or not visible) |
| List | `GET /orders?page_size=&page_token=` | `200` | `400` (invalid parameters) |
| Create | `POST /orders` | `201` + `Location: /orders/{id}` + body | `400` / `422` / `409` (uniqueness conflict) |
| Full replace | `PUT /orders/{id}` | `200` / `204`, or `201` if newly created (MUST) | `400` / `412` / `409` |
| Partial update | `PATCH /orders/{id}` | `200` (updated representation) | `400` / `412` / `409` / `422` |
| Delete | `DELETE /orders/{id}` | `204` | `404` / `409` (cannot delete in current state) |
| Start async job | `POST /reports` | `202` + status monitor | See `collections-and-async.md` |

- Creating via `POST` SHOULD return `201` + `Location` (RFC 9110 §9.3.3).
- Returning the created/updated representation in the response avoids forcing the client to immediately re-fetch.

## 4. Custom Operations

Operations that do not fit standard methods (cancel, approve, send, recalculate) should be modeled as explicit intent-driven operations rather than mutating a `status` field via `PATCH`, because they carry preconditions (valid state transitions) and side effects (refunds, notifications).

| Style | Example | Adoption |
|---|---|---|
| Colon-prefixed verb | `POST /orders/{id}:cancel` | Google AIP-136 |
| Action as a sub-resource | `POST /orders/{id}/cancellation` | Noun-oriented style |
| Verb sub-path | `POST /orders/{id}/cancel` | Common in production APIs |

- Always use `POST` (do not invent custom HTTP methods). Standardize on one style per project.
- If the resource cannot transition from its current state, return `409` (state conflict) and communicate the current state in Problem Details.
- Support `Idempotency-Key` for operations that move money or inventory.

## 5. Search: GET / QUERY / POST

| Situation | Choice |
|---|---|
| Criteria are short, fit in URL, want bookmarking/caching | `GET /orders?status=SHIPPED` |
| Criteria are large/structured, or should not appear in URLs (logs) | `QUERY /orders` (RFC 10008). Verify framework, proxy, CDN, and client support first; browsers require CORS preflight |
| Environment does not support `QUERY` | `POST /orders:search`. Document that it is safe (HTTP intermediaries do not treat `POST` as safe) |

`QUERY` status codes: missing/mismatched `Content-Type` -> `400`, unsupported media type -> `415`, unprocessable query content -> `422`, `QUERY` not supported -> `405` + `Allow`. Advertise supported query formats with the `Accept-Query` header.

## 6. Data Formats

- Timestamps: RFC 3339, UTC, uppercase `T` and `Z` (`2026-11-05T09:30:00Z`). Suffix property names with `_at` (e.g., `created_at`).
- Date-only: `2026-11-05` (`format: date`). Durations: ISO 8601 (`P1D`).
- Money: Never use floating-point numbers. Use `{"amount": "1234.50", "currency": "JPY"}` (`amount` as a decimal string, `currency` as ISO 4217).
- Countries / languages / currencies: ISO 3166-1 alpha-2 / ISO 639-1 (BCP 47) / ISO 4217.
- Always specify OpenAPI `format` on numbers (`int32`, `int64`, `decimal`, etc.). Represent integers exceeding `2^53` as strings for JavaScript safety.
- Use string enums and document that new values may be added over time (see `evolution.md`).
- Decide whether `null` and omission have distinct meanings. In `PATCH` (JSON Merge Patch), `null` means "remove this field".

## References
- RFC 9110: https://www.rfc-editor.org/rfc/rfc9110.html
- RFC 10008 (QUERY): https://www.rfc-editor.org/rfc/rfc10008.html
- Google AIP-121 / 136: https://google.aip.dev/121, https://google.aip.dev/136
- Zalando RESTful API Guidelines: https://opensource.zalando.com/restful-api-guidelines/
- Azure REST API Guidelines (PATCH, Merge Patch): https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md
