# API Review Checklist

Inspect the target files (OpenAPI specs, routes, handlers, use cases, repositories) against every applicable item below. For code-level vulnerabilities not covered here (injection, JWT verification implementation, cryptography), consult `review-checklist.md` in the `secure-coding` skill.

## Contents
1. Authorization and Authentication (commonly Critical / High)
2. Input, Limits, and Resources
3. HTTP Contract
4. Errors
5. Evolution and Compatibility
6. Layer Responsibilities
7. Output Format

## 1. Authorization and Authentication
- [ ] Every operation accepting an ID enforces object-level authorization (owner/tenant-scoped query or domain check) (API1)
- [ ] List, search, and export endpoints are scoped to the caller's authorization boundary (never trusting client-supplied `owner_id`)
- [ ] Access to another user's resource consistently returns `404` or `403`
- [ ] Admin and internal operations are guarded by separate scopes/roles with deny-by-default (API5)
- [ ] Every non-public endpoint requires authentication; intentionally public endpoints are marked explicitly
- [ ] Token `aud` is validated; tokens and keys are never passed in URLs (API2)
- [ ] Login, OTP, password reset, and SMS sending have dedicated strict rate limits (API2 / API4 / API6)
- [ ] Sensitive business flows (checkout, booking, coupons) have anti-automation limits and state-machine enforcement (API6)

## 2. Input, Limits, and Resources
- [ ] Request bodies are parsed into allowlisted DTOs, never bound directly to ORM or domain models (API3)
- [ ] Responses are serialized through DTOs without exposing internal fields or sensitive data (API3)
- [ ] `page_size` / `limit` have defaults and maximums; `offset` also has an upper bound (API4)
- [ ] Payload size, string lengths, array sizes, and upload sizes are capped (API4)
- [ ] Outbound HTTP calls have timeouts and validate responses (API10)
- [ ] Features fetching user-supplied URLs have SSRF protections (API7)
- [ ] Sort and filter keys are validated against allowlists

## 3. HTTP Contract
- [ ] Resources are plural nouns; no verbs in URLs (except custom operations)
- [ ] Method semantics are respected (`GET` has no side effects; `PUT` / `DELETE` are idempotent)
- [ ] Creation returns `201` + `Location`; `401` includes `WWW-Authenticate`; `405` includes `Allow`
- [ ] List endpoints support pagination
- [ ] Non-repeatable `POST` operations support `Idempotency-Key` or a secondary key
- [ ] Concurrently updated resources use `ETag` / `If-Match`
- [ ] Operations exceeding 1 second use `202` + status monitor
- [ ] `429` includes `Retry-After`
- [ ] `Content-Type` is validated (`415`), security headers are set, and CORS is minimal (API8)

## 4. Errors
- [ ] Errors are never returned with `200`
- [ ] Error format is consistent (RFC 9457 or existing convention)
- [ ] Exception messages, stack traces, SQL, and internal paths are never exposed
- [ ] Validation errors return all failures with field locations
- [ ] Error codes are documented as stable identifiers

## 5. Evolution and Compatibility
- [ ] No unintended breaking changes (`evolution.md` Section 1); any intentional breaking change has a versioning and deprecation plan
- [ ] Deprecated operations set `deprecated: true` and send `Deprecation` / `Sunset` headers
- [ ] Old versions, debug endpoints, and staging URLs are not exposed (API9)
- [ ] OpenAPI matches implementation (via response validation or tests)
- [ ] Spectral and `oasdiff` run in CI (or recommended if absent)

## 6. Layer Responsibilities
- [ ] Handlers do not call the DB directly (except small APIs explicitly adopting Level 0)
- [ ] Status code and HTTP header decisions are absent from use cases and domain
- [ ] Resource-level authorization lives in use cases / domain so non-HTTP entry points enforce it too
- [ ] Error mapping is centralized in one place
- [ ] Idempotency records and business results commit in the same transaction

## 7. Output Format

```markdown
## API Review Results: <target>

Context: <exposure scope, files reviewed, unreviewed scope>

| # | Severity | Location | Issue | Rationale | Recommended Fix |
|---|---|---|---|---|---|
| 1 | Critical | orders/http.py:42 | Any user can fetch another user's order by ID | OWASP API1:2023 | Scope query by `customer_id` / `tenant_id` and return `404` if not found |

### Fix Examples
<Layered fix code for critical/high findings>

### Not Checked
<Tools not run, files not inspected>
```

Severity guidelines:
- **Critical**: Unauthenticated or cross-user data read/write (API1 / API2 / API5, privilege escalation via mass assignment)
- **High**: Sensitive data exposure, unbounded resource consumption, SSRF, internal details leaked in errors
- **Medium**: Contract defects (errors returned as `200`, missing pagination, missing idempotency, breaking changes)
- **Low**: Naming/formatting inconsistencies, missing documentation
