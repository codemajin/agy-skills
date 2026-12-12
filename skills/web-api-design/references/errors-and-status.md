# Status Codes and Errors

## Contents
1. Status Code Selection Table
2. Normative Requirements (MUST / SHOULD)
3. RFC 9457 Problem Details
4. Error Code Design
5. Validation Errors
6. Mapping from Domain Errors

## 1. Status Code Selection Table

| Situation | Code |
|---|---|
| Malformed JSON, wrong parameter type or syntax | `400` |
| Syntactically valid, semantically unprocessable (business rule violation, nonexistent reference) | `422` |
| Missing, invalid, or expired credentials | `401` + `WWW-Authenticate` |
| Authenticated, but lacks function-level permission | `403` |
| Another user's object; hiding existence | `404` (permitted by RFC 9110) |
| Resource does not exist | `404`; use `410` if known to be permanently gone |
| Method not allowed | `405` + `Allow` |
| Cannot satisfy `Accept` header | `406` |
| State conflict (uniqueness constraint, invalid transition, same idempotency key in flight) | `409` |
| Precondition failed (e.g., `If-Match` mismatch) | `412` |
| Required precondition header missing | `428` (RFC 6585) |
| Request payload too large | `413` |
| Unsupported `Content-Type` | `415` |
| Rate limit exceeded | `429` + `Retry-After` (RFC 6585) |
| Unexpected server failure | `500` (do not leak details) |
| Upstream dependency failure / timeout | `502` / `504` |
| Overload / maintenance | `503` + `Retry-After` |

Decide and standardize the boundary between `400` and `422` across the project. When unsure, use `400` for failures caught at parse/type-checking time and `422` for failures requiring semantic evaluation.

## 2. Normative Requirements (RFC 9110 §15)

- `401` MUST include a `WWW-Authenticate` header. Example: `WWW-Authenticate: Bearer realm="api", error="invalid_token"`.
- `405` MUST include an `Allow` header.
- `PUT` creating a new resource MUST return `201`. `POST` creating a resource SHOULD return `201` + `Location`.
- `204` MUST NOT contain a response body.
- `4xx` / `5xx` responses SHOULD include an explanation in the body.
- `409` SHOULD include enough information for the client to recognize the source of the conflict.
- Never return errors with `200`. Proxies, monitoring, and retry logic depend on status codes.

## 3. RFC 9457 Problem Details

Use `Content-Type: application/problem+json`. Servers may return it even when the client did not list it in `Accept`.

| Member | Meaning | Notes |
|---|---|---|
| `type` | URI identifying the problem type (defaults to `about:blank`) | Stable absolute URI; ideally resolves to documentation |
| `title` | Short summary of the problem type | Must not vary per occurrence |
| `status` | HTTP status code | MUST match the actual HTTP response status |
| `detail` | Occurrence-specific explanation to help the client fix the issue | Never include exception messages, SQL, or stack traces; clients should not parse it |
| `instance` | URI identifying this specific occurrence | Useful as a support/correlation ID |
| Extension members | Optional | Clients MUST ignore unknown extensions |

```http
HTTP/1.1 409 Conflict
Content-Type: application/problem+json

{
  "type": "https://api.example.com/problems/order-not-cancellable",
  "title": "Order cannot be cancelled in its current state",
  "status": 409,
  "detail": "Order is already SHIPPED.",
  "instance": "/problems/occurrences/7f3c2a",
  "code": "ORDER_NOT_CANCELLABLE",
  "current_status": "SHIPPED"
}
```

- If multiple distinct problems occur at once, return the most important one.
- For `500`, return only `type: about:blank`, a generic `title`, and a correlation ID (`instance` or request ID), logging full details server-side.

## 4. Error Code Design

- Use the `type` URI or an extension member `code` as the machine-readable discriminator. Same error -> same identifier; different errors -> different identifiers (Google AIP-193).
- Error identifiers are part of the contract. Once published, never rename or change them (Azure forbids modifying `error.code`).
- Adding new error codes to an existing API can break clients that do not recognize them. Document upfront that unknown codes must be handled as generic errors.
- Expose request-specific values (IDs, balances, current state) as structured extension members rather than embedding them in prose.
- If an existing API uses a custom error envelope (e.g., `{"error": {"code", "message", "details"}}`), stay consistent with it. Migrate only in a new major version.

## 5. Validation Errors

Return all validation errors at once so the client can fix them in a single round-trip. Identify field locations with JSON Pointer (RFC 6901).

```json
{
  "type": "https://api.example.com/problems/validation-error",
  "title": "Request validation failed",
  "status": 400,
  "errors": [
    {"pointer": "/items/0/quantity", "detail": "must be greater than 0"},
    {"pointer": "/shipping_address/postal_code", "detail": "is required"}
  ]
}
```

For query parameter or header errors, use a distinct extension field name such as `parameter` or `header` instead of `pointer`.

## 6. Mapping from Domain Errors

Use cases and the domain return HTTP-agnostic error types; a single outer-layer exception handler / presenter maps them to HTTP responses (see `layering.md`).

| Domain Error | HTTP |
|---|---|
| `NotFound` (nonexistent or unauthorized to view) | `404` |
| `ValidationFailed` | `400` / `422` |
| `Unauthenticated` | `401` |
| `Forbidden` (lacks function-level permission) | `403` |
| `Conflict` / `InvalidStateTransition` | `409` |
| `PreconditionFailed` (version mismatch) | `412` |
| `QuotaExceeded` | `429` |
| Unexpected exception | `500` (log details, return generic body) |

## References
- RFC 9110 §15: https://www.rfc-editor.org/rfc/rfc9110.html
- RFC 9457: https://www.rfc-editor.org/rfc/rfc9457.html
- RFC 6585 (428, 429): https://www.rfc-editor.org/rfc/rfc6585
- Google AIP-193: https://google.aip.dev/193
- Azure REST API Guidelines: https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md
- OWASP REST Security Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html
