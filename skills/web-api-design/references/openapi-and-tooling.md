# OpenAPI and Verification Tooling

## Contents
1. Choosing an OpenAPI Version
2. Authoring Conventions
3. Linting (Spectral)
4. Breaking-Change Detection (`oasdiff`)
5. Mocking and Testing
6. CI Example

## 1. Choosing an OpenAPI Version

| Situation | Version |
|---|---|
| Existing specification | Keep its current version (upgrade in a separate change if needed) |
| New specification | `3.1` (JSON Schema 2020-12 compatible; broad tooling support) |
| Need `QUERY` method, SSE / JSON Lines streaming, or OAuth Device Flow | `3.2` (released 2025-09, backwards compatible with 3.1). Verify code generator, gateway, and doc generator support for 3.2 first |

Key additions in 3.2: `query` operation, `additionalOperations` (other HTTP methods), `in: querystring` (single schema for the full query string), `itemSchema` (individual stream events), Tag `summary` / `parent` / `kind`, OAuth Device Authorization Flow, and `oauth2MetadataUrl`.

## 2. Authoring Conventions

- Publish as a single self-contained specification. Any external `$ref` must point to an immutable URL (Zalando #101, #234).
- Give every operation an `operationId`, `summary`, and both success and error responses (including `4XX` / `default`).
- Reference a shared `Problem` schema via `$ref` for errors (see `assets/openapi-skeleton.yaml`).
- Separate request and response schemas (`OrderCreate` / `OrderUpdate` / `Order`). Do not rely solely on `readOnly` (tools handle it inconsistently).
- Specify `maxLength` on strings, `maxItems` on arrays, and `minimum` / `maximum` + `format` on numbers (OWASP API4; also checked by the Spectral OWASP ruleset).
- Define additional-property policy: set `additionalProperties: false` on requests (reject unknown fields to catch typos and over-posting) and leave responses open (for compatible evolution).
- Define `securitySchemes` and attach `security` to every operation. Explicitly mark public endpoints with `security: []`.
- Use string enums and note in `description` that values may expand over time.
- Never list non-production URLs (staging, dev) in `servers` of a public specification (API9).

## 3. Linting (Spectral)

```yaml
# .spectral.yaml (full example in assets/spectral.yaml)
extends:
  - spectral:oas
  - "@stoplight/spectral-owasp-ruleset"   # v2.x covers OWASP API Top 10 2023
rules:
  owasp:api8:2023-define-cors-origin: off  # disable inapplicable rules with a documented reason
```
```bash
npm i -D @stoplight/spectral-cli @stoplight/spectral-owasp-ruleset
npx spectral lint openapi.yaml --fail-severity=error
```
- Spectral only inspects the specification; it cannot catch code-level bugs such as missing authorization checks.
- The OWASP ruleset is strict and typically produces many findings initially (even the first draft of the starter template had 34 errors). The three most common categories should all be fixed in the spec:
  - `owasp:api4:2023-string-limit` / `integer-limit` / `integer-format`: `maxLength` (or `enum`) on every string, `format` and `minimum` / `maximum` on every integer
  - `owasp:api4:2023-rate-limit`: rate-limit header (`RateLimit`, `RateLimit-Limit` + `RateLimit-Reset`, or `X-RateLimit-Limit`) on all `2xx` / `4xx` responses (`3xx` and `5xx` excluded), and `Retry-After` on `429`
  - `owasp:api8:2023-define-error-responses-500` / `define-error-validation`: `500` and `400` / `422` on every operation
- Disable genuinely inapplicable rules with a comment explaining why, or scope exclusions with `overrides`. See `assets/spectral.yaml` for the starter configuration (`assets/openapi-skeleton.yaml` passes with 0 errors and 0 warnings, verified on Spectral 6.17.0 + ruleset 2.0.1):
  - `owasp:api8:2023-define-cors-origin`: disable for APIs not called cross-origin from browsers, where omitting CORS headers is the secure behavior
  - `owasp:api2:2023-no-credentials-in-url`: false-positives on query parameters whose name contains `token` (e.g., `page_token`). Verify it is not a real credential before disabling
  - `owasp:api2:2023-short-lived-access-tokens`: the OAuth client credentials flow does not issue refresh tokens (RFC 6749 §4.4.3), so disable only for that flow via `overrides`. Note that `files` paths in `overrides` are resolved relative to the ruleset file's directory, and the JSON Pointer embeds the `securitySchemes` name—moving the spec or renaming the scheme silently breaks the override
  - `owasp:api2:2023-jwt-best-practices`: if using JWTs, include `RFC8725` (no space) in the security scheme's `description`
- Some editor extensions cannot resolve npm packages; in that case, use the full CDN URL of the ruleset in `extends`.

## 4. Breaking-Change Detection (`oasdiff`)

```bash
# Compare before (main) and after; fail on any breaking change
oasdiff breaking base/openapi.yaml openapi.yaml --fail-on ERR
oasdiff changelog base/openapi.yaml openapi.yaml       # human-readable changelog
```
- Classifies changes as Breaking / Warning / Info; anything not provably safe is treated as Breaking.
- Examples: removing without deprecation (Breaking), adding a required request property (Breaking), changing a response type (Breaking), removing a request parameter (Warning).
- With `deprecated: true` + `x-sunset: "2027-06-30"`, `oasdiff` flags removal before the sunset date as Breaking.
- Flag names can vary by version; run `oasdiff breaking --help` to confirm before use.

## 5. Mocking and Testing

- Mocking: Prism (`npx @stoplight/prism-cli mock openapi.yaml`) lets client development start before backend implementation.
- Contract conformance testing:
  - Validate responses against the OpenAPI schema (via response validation middleware or test assertions).
  - Schemathesis: generates inputs from the spec to uncover `5xx` errors, schema violations, and stateful bugs. Run via the `monkey-test` skill (never target production).
  - Consumer-driven contract tests (e.g., Pact) complement spec validation by verifying what real consumers actually depend on.
- Negative security tests (write explicitly):
  - Get / update / delete using another user's ID -> `404` / `403`
  - Submit non-writable fields (`role`, `owner_id`, `price`, `status`) -> ignored or `400`
  - `page_size=100000`, oversized payload -> clamped / `413`
  - Invalid `Content-Type` -> `415`; disallowed HTTP method -> `405` + `Allow`
  - Missing token -> `401` + `WWW-Authenticate`; insufficient scope -> `403`

## 6. CI Example

```yaml
# .github/workflows/api-contract.yml (example; pin action versions to commit SHAs)
name: api-contract
on: pull_request
permissions:
  contents: read
jobs:
  contract:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<commit-sha>
        with: { fetch-depth: 0 }
      - run: npx --yes @stoplight/spectral-cli lint openapi.yaml --fail-severity=error
      - run: git show origin/${{ github.base_ref }}:openapi.yaml > /tmp/base.yaml
      - run: docker run --rm -v "$PWD:/w" -v /tmp:/t tufin/oasdiff breaking /t/base.yaml /w/openapi.yaml --fail-on ERR
```
For secure CI authoring (pinning actions by SHA, least-privilege permissions), see `supply-chain-and-ci.md` in the `secure-coding` skill.

## References
- OpenAPI 3.2 announcement: https://www.openapis.org/blog/2025/09/23/announcing-openapi-v3-2
- OpenAPI Specification: https://spec.openapis.org/oas/v3.2.0.html
- Spectral OWASP Ruleset: https://blog.stoplight.io/spectral-owasp-api-security-ruleset
- oasdiff: https://www.oasdiff.com/docs/breaking-changes
- Zalando (#100-101, #171, #234): https://opensource.zalando.com/restful-api-guidelines/
- Schemathesis: https://github.com/schemathesis/schemathesis
