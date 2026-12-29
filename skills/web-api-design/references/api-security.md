# API Security (Design-Time)

For code-level security implementation (JWT verification code, SQL/command injection, password hashing, cryptography), consult the `secure-coding` skill. This reference covers per-endpoint security decisions made during API design.

## Contents
1. OWASP API Security Top 10 2023 Design Mitigations
2. Completing the Endpoint Security Table
3. Choosing an Authentication Scheme
4. Tokens and Scopes
5. Response Headers, CORS, and `Content-Type`
6. GraphQL Considerations
7. Third-Party APIs and AI Agent Consumers

## 1. OWASP API Security Top 10 2023 Design Mitigations

As of 2026-11, the latest API edition is 2023 (separate from the general web OWASP Top 10:2025).

| ID | Risk | Design-Time Mitigation |
|---|---|---|
| API1 | BOLA (Broken Object Level Authorization) | On every operation accepting an ID, verify server-side whether this principal may perform this action on this object. Include owner/tenant predicates in repository queries. Unguessable IDs are not a mitigation. Return `404` to hide existence |
| API2 | Broken Authentication | Delegate auth to an IdP or proven library. Apply strict rate limits to login, token issuance, password reset, and OTP endpoints. Never put tokens in URLs |
| API3 | BOPLA (Broken Object Property Level Authorization) | Writes: restrict accepted fields via request DTOs / allowlists (mass assignment protection; never rely on denylists alone). Reads: restrict returned fields via response DTOs (never expose password hashes, internal flags, or others' PII) |
| API4 | Unrestricted Resource Consumption | Cap payload size, string lengths, array sizes, `page_size`, and upload sizes. Enforce rate limits and timeouts. Cap and alert on SMS, email, and paid third-party API calls |
| API5 | BFLA (Broken Function Level Authorization) | Separate admin operations onto dedicated paths and scopes, deny by default. Verify changing the HTTP method (`GET` -> `DELETE`) cannot bypass authorization |
| API6 | Unrestricted Access to Sensitive Business Flows | Identify flows vulnerable to automation (checkout, booking, invites, posting, coupons) and enforce per-principal limits, state-machine step enforcement, and bot mitigation where needed |
| API7 | SSRF | Any feature fetching a user-supplied URL (webhook registration, image import, OGP fetching) must allowlist destinations and block internal addresses (see `secure-coding` for implementation) |
| API8 | Security Misconfiguration | Restrict CORS to required origins, set security headers, return `405` for disallowed methods, never leak error details, enforce TLS only, disable debug endpoints in production |
| API9 | Improper Inventory Management | Maintain an inventory of all hosts, versions, and environments. Retire old versions and never expose `/debug` or `/internal`. Omit staging URLs from public specs |
| API10 | Unsafe Consumption of APIs | Treat third-party API responses as untrusted input and validate them. Do not blindly follow redirects. Never disable TLS verification. Enforce timeouts and response size caps |

## 2. Completing the Endpoint Security Table

Fill out the table from `SKILL.md` Step 4 for every endpoint. Example:

| Method & Path | Authentication | Scope / Role | Object-Level Authorization | Writable Fields | Excluded from Response | Limits |
|---|---|---|---|---|---|---|
| `POST /v1/orders` | OAuth (user) | `orders.write` | Creator = token principal (ignore `customer_id` in body) | `items[].sku`, `items[].quantity`, `shipping_address` | `internal_cost`, `fraud_score` | `items` <= 100, body <= 64KB, 10/min per principal |
| `GET /v1/orders/{id}` | Same | `orders.read` | `order.customer_id == principal` or same-tenant `support` role; else `404` | — | Same | 600/min per principal |
| `POST /v1/orders/{id}:cancel` | Same | `orders.write` | Owner only; `409` if state != `PAID` | `reason` | — | 10/min per principal |
| `GET /v1/admin/orders` | OAuth (staff) | `orders.admin` | All orders within tenant | — | Card numbers | `page_size` <= 100 |
| `GET /v1/orders/{id}` (partner, S2S) | OAuth client credentials | `orders.read` | `order.partner_id == token.partner_id` (tenant-scoped; any customer within partner); else `404` | — | Other partners' data | 600/min per partner |

Authorization granularity varies by API: user-scoped (own resources only), tenant-scoped (any resource in the same organization), or combined (within tenant, further restricted by role or assignment). Specify which applies per endpoint. Always derive tenant/partner IDs from verified token claims—never from request bodies or query strings.

- An empty "Object-Level Authorization" cell—or one that only says "logged in"—signals a BOLA risk.
- Listing `id`, `owner_id`, `role`, `status`, `price`, or `created_at` under "Writable Fields" signals a BOPLA risk.

## 3. Choosing an Authentication Scheme

| Consumer | Scheme | Notes |
|---|---|---|
| Browser SPA / mobile app (acting as user) | OAuth 2.0 Authorization Code + PKCE (`S256`); OIDC for login | Never use Implicit or ROPC (password grant) (RFC 9700). For SPAs, also consider a BFF keeping tokens server-side |
| Same-origin browser app | Session cookie (`HttpOnly; Secure; SameSite`) | Cookie auth requires CSRF protection (see `web-frontend.md` in `secure-coding`) |
| Server-to-server (partner / internal) | OAuth client credentials, mTLS, workload identity | Separate scopes per client |
| Lightweight developer access | API key | Never protect high-value resources with an API key alone. Send in headers (never URLs). Store hashed; support rotation and revocation |
| High-assurance (e.g., finance) | Sender-constrained tokens: DPoP (RFC 9449) or mTLS | Prevents stolen tokens from being replayed elsewhere. Verify DPoP per RFC 9449 |
| Incoming webhooks | Signature verification (see `webhooks-and-protocols.md`) | Do not rely solely on IP allowlists |

- OAuth 2.1 is still a draft as of 2026-11 (`draft-ietf-oauth-v2-1-16`). Cite RFC 9700 (OAuth 2.0 Security BCP) as the finalized standard.
- Never omit authentication on internal APIs (once an attacker enters the network, unauthenticated internal APIs expose everything).

## 4. Tokens and Scopes

- Validate that the access token's `aud` claim matches your API (reject tokens intended for other APIs). For signature, `iss`, `exp`, and algorithm pinning, see `auth-and-access-control.md` in `secure-coding`.
- Scopes express coarse-grained permissions (`orders.read`, `orders.write`, `orders.admin`). Having a scope never replaces object-level authorization (API1).
- Standardize scope naming across the project (e.g., Zalando's `<app-id>.<read|write>`). Declare required scopes in OpenAPI `security`.
- Read roles and tenant IDs from verified token claims or server-side records—never trust request bodies or headers.

## 5. Response Headers, CORS, and `Content-Type`

Recommended headers for API responses readable by browsers (OWASP REST Security Cheat Sheet):
```http
Cache-Control: no-store
Content-Security-Policy: frame-ancestors 'none'
Content-Type: application/json            # must match actual body
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
```
- Configure `Cache-Control` individually for public CDN-cacheable responses (authenticated responses must be `private` or `no-store`).
- CORS: omit CORS headers if browsers do not call the API cross-origin. When needed, allowlist specific origins—never reflect `Origin` verbatim, and never combine `Access-Control-Allow-Credentials: true` with `*`.
- Reject unsupported `Content-Type` on requests with bodies using `415`; return `406` when content negotiation fails. Never copy `Accept` into `Content-Type`.
- Reject payloads exceeding the size limit with `413`.
- Never place tokens, API keys, passwords, or PII in query strings (leaked into access logs, proxies, and browser history).

## 6. GraphQL Considerations

- Enforce query depth limits, per-field item count limits, and query cost analysis where needed.
- Rate-limit by operation count / query cost rather than HTTP request count (a single HTTP request can pack many operations).
- Disable introspection, GraphiQL, and field-name suggestions ("Did you mean") in production.
- Disallow batching / aliasing for sensitive mutations (login, OTP).
- Enforce authorization in every resolver (both edges and nodes). Check generic fetchers like `node(id:)` for authorization bypasses.
- Enforce per-resolver and overall query timeouts. Mask errors and log details server-side.

## 7. Third-Party APIs and AI Agent Consumers

- Design assuming scripts and AI agents will call endpoints rapidly and exhaustively. Authorization flaws are exploited far faster and at larger scale than via human UI interaction (BOLA remained #1 in 2026 industry reports).
- "The client wouldn't send that" and "it's not shown in the UI" are not security controls.
- When AI agents call your API, issue agent-specific credentials with minimal scopes, and enforce user-level authorization whenever acting on behalf of a user.

## References
- OWASP API Security Top 10 2023: https://api-security.owasp.org/editions/2023/en/0x11-t10
- OWASP REST Security Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html
- OWASP Mass Assignment Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Mass_Assignment_Cheat_Sheet.html
- OWASP GraphQL Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/GraphQL_Cheat_Sheet.html
- RFC 9700 OAuth 2.0 Security BCP: https://www.rfc-editor.org/rfc/rfc9700.html
- RFC 9449 DPoP: https://www.rfc-editor.org/rfc/rfc9449
- OAuth 2.1 draft: https://datatracker.ietf.org/doc/draft-ietf-oauth-v2-1/
- Zalando (#104-105, #225): https://opensource.zalando.com/restful-api-guidelines/
