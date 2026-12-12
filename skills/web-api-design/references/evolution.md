# API Evolution: Compatibility, Versioning, and Deprecation

## Contents
1. Compatible vs. Breaking Changes
2. Client Assumptions to Document
3. Versioning Strategies
4. Handling Breaking-Change Requests
5. Deprecation and Sunset Notices

## 1. Compatible vs. Breaking Changes

Based primarily on Google AIP-180, supplemented by Azure and Zalando guidelines.

| Change | Classification |
|---|---|
| Adding an endpoint, optional request field, or response field | Compatible (provided omitting it preserves existing behavior) |
| Adding a value to a request enum | Compatible |
| Adding a value to a response enum | **Caution**: breaks clients that cannot handle unknown values. Compatible only if documented upfront that enum values may grow |
| Returning a new error code or status code | Caution (Azure advises against adding top-level error codes to existing APIs) |
| Removing a field, endpoint, enum value, or parameter | Breaking |
| Renaming (field, path, or casing convention `snake_case` -> `camelCase`) | Breaking (equivalent to remove + add) |
| Changing type or format (number -> string, IPv4 -> IPv6, date format) | Breaking |
| Adding a required field, or changing optional -> required | Breaking (even with a default) |
| Changing defaults, omission behavior, or `null` vs. omitted semantics | Breaking |
| Tightening constraints (shorter max length, stricter pattern) | Breaking. Loosening constraints can also break client validators or DB column widths—AIP-180 treats changing string length limits as incompatible |
| Retrofitting pagination onto an unpaginated list | Breaking |
| Tightening authorization or scopes (previously allowed request now returns `403`) | Breaking |
| Changing undocumented but observable behavior (e.g., sort order) | Potentially breaking if consumers depend on it |

Use `oasdiff` for automated detection (see `openapi-and-tooling.md`). Behavioral changes (sort order, default semantics) do not appear in spec diffs and require human review.

## 2. Client Assumptions to Document

Document the following rules so you have room to evolve the API compatibly (Zalando #108):

- Ignore unknown fields
- Handle unknown enum values gracefully (fall back to "other" / default)
- Handle unknown error codes based on the HTTP status code class
- Do not rely on item ordering unless explicitly guaranteed

## 3. Versioning Strategies

No single RFC standard exists. Follow the existing API's strategy; for new APIs, choose from:

| Strategy | Example | Used By | Pros / Cons |
|---|---|---|---|
| Path (default) | `/v1/orders` | Google AIP-185, most APIs | Simple; easy for routing, gateways, and logs / URL changes per version |
| Date (header / query) | `Stripe-Version: 2026-09-30`, `?api-version=2024-01-01` | Stripe, GitHub, Shopify, Azure | Supports frequent incremental changes; consumers pin versions / requires server-side version transformation layers |
| Media type | `Accept: application/vnd.example.order.v2+json` | Zalando | Versions per representation / harder for clients and tooling |

- Bump major versions (`v1` -> `v2`) only for breaking changes—never for compatible changes.
- Keep protecting older versions (authentication, rate limiting, security patches) until retired. Abandoned versions are OWASP API9 (Improper Inventory Management).
- Preview versions (`v2beta`, `-preview`) allow breaking changes but should be time-boxed (Azure: within 1 year).

## 4. Handling Breaking-Change Requests

Do not implement immediately—propose options in the following order. Only `internal` APIs where all callers are known and updated simultaneously can shorten this process.

1. **Assess whether it is breaking** (Section 1 table) and identify which consumers will break.
2. **Propose an additive change first.** E.g., add a new field and mark the old field deprecated; for naming convention changes, adopt the new naming only in a new version.
3. **Evaluate consumer-side transformation.** If only your own frontend wants the change, transform it in the frontend or a BFF instead of changing the public API. Every new API version adds another contract to maintain, so consumer-side transformation is the lightest option.
4. If unavoidable, **run a new version in parallel** (`/v2` or new date version). Internally adapt the old version to the new implementation to keep maintenance manageable.
5. **Announce deprecation**: mark `deprecated: true` in OpenAPI, send `Deprecation` / `Sunset` / `Link` headers, publish migration guides, and agree on timelines with partners (Zalando #185-186).
6. **Monitor usage**: track who still calls the old version or uses deprecated fields (by API key / client ID).
7. **Retire**: only after the `Sunset` date and once usage drops to zero. Return `410 Gone` or `404` after retirement.

Run `oasdiff` in CI to block unintended breaking changes before merge.

**Default when non-interactive or asked to implement immediately**: Do not touch the existing version.
- If the recommended approach is consumer-side transformation and that code (frontend/BFF) is in the workspace, implement the transformation there.
- Otherwise, implement additively (new version routes or new fields) so it can be **deployed unpublished** (behind a default-off feature flag, excluded from public OpenAPI, or blocked at the gateway). If what you implemented differs from the recommended option, explain why.
- Leave publication, deprecation notices, and retirement dates pending user decision. Migration windows must be agreed with consumers (and contracts for partners)—never invent arbitrary month counts as defaults.

### Implementation Notes When Changing Naming or Shape Across Versions
- Separate response DTO types per version, while sharing use cases, authorization, rate limiting, and limits. Dropping protections on a new version is a common failure (API9).
- Trace every type appearing in responses—nested models, pagination envelopes, error extension members—when creating the new version. RFC 9457 standard members (`type`, `title`, `status`, `detail`, `instance`) remain fixed regardless of naming convention.
- Responses that bypass framework schemas (returning raw dicts or hand-built JSON) will not apply naming conversions; route the new version through typed schemas.
  - Example: Pydantic v2 uses `alias_generator=to_camel` with FastAPI's `response_model` (which serializes by alias by default). Note that the flag to also accept field names varies by Pydantic version (`populate_by_name`, or `validate_by_name` in 2.11+).
- Do not rename old-version DTO classes (changing OpenAPI component names breaks generated clients).
- Lock old-version responses with tests (response snapshots or `oasdiff`).

## 5. Deprecation and Sunset Notices

```http
HTTP/1.1 200 OK
Deprecation: @1798761600
Sunset: Wed, 30 Jun 2027 00:00:00 GMT
Link: <https://developer.example.com/migrations/v1-to-v2>; rel="deprecation"; type="text/html"
Link: </v2/orders>; rel="successor-version"
```
- `Deprecation` (RFC 9745, 2025-03): signals the resource is deprecated or scheduled for deprecation. Value is a Structured Field Date (`@` + Unix seconds), which may be in the past or future.
- `Sunset` (RFC 8594): scheduled date/time when the resource will stop responding, in HTTP-date format. `Sunset` must not precede `Deprecation`.
- The two headers use different date formats for historical reasons (noted in RFC 9745)—do not mix them up.
- In OpenAPI, set `deprecated: true`, and add `x-sunset` if using `oasdiff` sunset enforcement.

## References
- Google AIP-180 / 185: https://google.aip.dev/180, https://google.aip.dev/185
- Azure REST API Guidelines: https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md
- Zalando (#106-116, #185-191): https://opensource.zalando.com/restful-api-guidelines/
- RFC 9745: https://www.rfc-editor.org/rfc/rfc9745.html
- RFC 8594: https://www.rfc-editor.org/rfc/rfc8594
- oasdiff: https://www.oasdiff.com/docs/breaking-changes
- OWASP API9:2023: https://api-security.owasp.org/editions/2023/en/0xa9-improper-inventory-management
