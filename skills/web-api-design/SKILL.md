---
name: web-api-design
description: >
  Designs, implements, reviews, and evolves HTTP/JSON Web APIs following RFC 9110, RFC 9457 (Problem Details),
  RFC 9745/8594 (Deprecation/Sunset), OpenAPI 3.1/3.2, Google AIP / Azure / Zalando guidelines, and OWASP API
  Security Top 10 2023. Covers resources/URLs, status codes, error formats, pagination, idempotency keys, ETags,
  long-running operations, rate limiting, versioning/deprecation, per-endpoint auth/limits, webhook signatures,
  layering, and verification with Spectral and oasdiff. Use when mentioning REST/Web API design, endpoints,
  OpenAPI/Swagger, pagination, versioning, idempotency, rate limiting, webhooks, or API security—and proactively
  when adding/changing HTTP routes or response formats. Pair with clean-architecture, secure-coding, and
  monkey-test.
---

# web-api-design

A skill for designing, implementing, and reviewing HTTP/JSON Web APIs in the order: **Contract (OpenAPI) -> Cross-cutting conventions -> Per-endpoint security -> Layer assignment -> Automated verification**.
Decisions are grounded first in finalized standards (RFCs), and where no standard exists, in the Google AIP, Azure, and Zalando API guidelines.

## Core Principles

1. **Define the contract first.** Before writing code, define resources, methods, status codes, schemas, and errors in OpenAPI. Changing the contract afterward breaks consumers. Even when implementation comes first, verify the generated specification against the same criteria.
2. **Follow existing conventions.** If an existing API already has naming (`snake_case` / `camelCase`), an error format, or a versioning strategy, follow it. Rewriting an existing API just to match guidelines is itself a breaking change.
3. **Distinguish finalized standards from drafts.** RFC 9110 / 9457 / 9745 / 8594 / 10008 / 6585 are finalized standards. `Idempotency-Key` and `RateLimit` headers are IETF drafts (as of 2026-11: draft-08 / draft-11), and OAuth 2.1 is not yet an RFC. When adopting a draft, explicitly note "draft (version)" in design documents and comments.
4. **Adjust strictness by exposure scope.** Versioning strategy, breaking-change procedures, limits, and documentation visibility differ across `public`, `partner`, and `internal` APIs (see Decision Table 2 below).
5. **Enforce authorization per endpoint, on the server, down to the object level.** The #1 risk in OWASP API Top 10 2023 is still BOLA (accessing another user's object). Assume APIs will be called rapidly by scripts and AI agents; hiding UI elements or validating on the client is not authorization.
6. **Confine HTTP concepts to the outer layer.** Handlers perform only format validation, DTO conversion, and error mapping; authorization and business decisions belong in use cases and the domain. Keeping status codes and headers out of inner layers ensures the same rules apply to non-HTTP entry points (jobs, message queues).
7. **Verify with tools, and never claim unverified checks.** Lint with Spectral (+ OWASP ruleset) and detect breaking changes with oasdiff. If a tool was not run, show the command and state "Not run".

## Workflow

Which steps to run depends on the entry point (see Decision Table 1). Each step specifies the exit criteria required before proceeding.

### Step 1: Understand the Context

Check the following. Read project files (existing OpenAPI specs, routes, error handlers, middleware) to find answers without asking unnecessarily:

- **Entry point**: New design / adding or implementing endpoints / review / modifying an existing API
- **Exposure scope**: `public` (general public) / `partner` (contracted external parties) / `internal` (internal organization)
- **Existing conventions**: Naming, error format, versioning, pagination, authentication, framework
- **Consumers**: Browsers (cookie auth? CORS needed?) / server-to-server / mobile / AI agents

Ask questions only when the exposure scope is unknown and the answer would significantly alter the design. Otherwise, state assumptions explicitly (e.g., "Assuming `internal`") and proceed. In non-interactive contexts such as subagents, state assumptions clearly and complete the task end-to-end.

Exit criteria: Entry point, exposure scope (or assumption), and existing conventions to follow are written down.

### Step 2: Design Resources and Operations

Read [http-and-resources.md](references/http-and-resources.md) and [errors-and-status.md](references/errors-and-status.md).

- Define resources (plural nouns) and hierarchy, mapping them to standard methods (get, list, create, update, delete). Define operations that do not fit (cancel, approve, etc.) as custom operations.
- Respect method semantics (`safe` / `idempotent`) and status code norms (`201` + `Location`, `401` + `WWW-Authenticate`, `405` + `Allow`, etc.).
- Define separate schemas for requests and responses (create, update, response). Exclude server-assigned fields (ID, creation timestamp, owner) from request schemas.
- Default to RFC 9457 (`application/problem+json`) for errors, or follow the existing error format if one exists.

Exit criteria: Endpoint list (method, path, success and primary error status codes, request/response schemas) is complete.

### Step 3: Define Cross-Cutting Conventions

Consult only the applicable reference files to decide conventions:

| When Needed | What to Decide | Reference |
|---|---|---|
| Returning a list | Pagination (default: cursor-based), `page_size` default and max, filter/sort allowlists | [collections-and-async.md](references/collections-and-async.md) |
| Operations > 1 second, batch jobs | `202` + status monitor, partial success for bulk operations | [collections-and-async.md](references/collections-and-async.md) |
| Create, payment, inventory, or other non-repeatable writes | `Idempotency-Key` (draft) or secondary key | [reliability.md](references/reliability.md) |
| Concurrent updates to the same resource | `ETag` + `If-Match` (`412`), `428` if required | [reliability.md](references/reliability.md) |
| External exposure or expensive operations | Rate limiting (`429` + `Retry-After`; `RateLimit` headers optional) | [reliability.md](references/reliability.md) |
| `partner` or `public` scope, or modifying an existing API | Versioning strategy, compatibility rules, `Deprecation` / `Sunset` | [evolution.md](references/evolution.md) |
| Sending or receiving external event notifications | Webhook signing, retries, deduplication, SSRF protection | [webhooks-and-protocols.md](references/webhooks-and-protocols.md) |

Exit criteria: Strategy and concrete values (limits, expiration periods, etc.) are decided for every applicable row above.

### Step 4: Define Per-Endpoint Security

Read [api-security.md](references/api-security.md) and produce the **Endpoint Security Table**—this is a primary design deliverable:

| Method & Path | Authentication | Required Scope / Role | Object-Level Authorization (Whose Resource) | Writable Fields | Restricted Response Fields | Limits (Size / Count / Rate) |
|---|---|---|---|---|---|---|

- Each column maps to OWASP API Top 10: API1 (BOLA), API2 (Authentication), API3 (BOPLA), API4 (Resource Consumption), and API5 (BFLA). Check API6–API10 (business flows, SSRF, misconfiguration, inventory management, unsafe consumption of third-party APIs) using the checklist in the reference.
- Choose authentication schemes (OAuth 2.0 + PKCE, client credentials, API keys, mTLS / DPoP) using the decision table in the reference.
- **Code-level security implementation** (JWT validation code, password hashing, injection prevention) belongs to the `secure-coding` skill. Read `secure-coding` as well when moving to implementation.

Exit criteria: Every endpoint has a completed row in the Endpoint Security Table, and applicable API6–API10 items are verified.

### Step 5: Assign to Layers and Implement

Read [layering.md](references/layering.md) for the responsibility placement table and code examples (Python / TypeScript / Go).

- **handler**: Routing, format validation, extracting the authenticated principal, mapping request DTO -> use case input (allowlisted fields only), mapping result -> response DTO, mapping errors -> Problem Details (single exception handler).
- **use case / domain**: Resource-level authorization (owner/tenant), business validation, state transitions, returning domain errors.
- **infrastructure**: Repositories (queries scoped by tenant/owner, version-checked conditional updates), idempotency key storage.
- Follow the `clean-architecture` skill for overall layer structure (directory layout, port boundaries, DI). Even when omitting layers for a small CRUD API, never omit object-level authorization or DTO field allowlisting.

Exit criteria: Designed endpoints are implemented, and it is clear where each endpoint's authorization and limits from the Endpoint Security Table are enforced in code. If implementation is not requested (language-agnostic design only), provide the responsibility table from `layering.md` Section 1 tailored to this API plus pseudocode for one key operation.

### Step 6: Verify and Output

Read [openapi-and-tooling.md](references/openapi-and-tooling.md).

1. Lint OpenAPI with Spectral + `@stoplight/spectral-owasp-ruleset`. Use [assets/openapi-skeleton.yaml](assets/openapi-skeleton.yaml) as a starter template and [assets/spectral.yaml](assets/spectral.yaml) for configuration. The OWASP ruleset is strict: fix findings by enriching the spec, and disable only genuinely inapplicable rules with a documented reason.
2. When modifying an existing API, compare before/after specs with `oasdiff` to verify there are no breaking changes.
3. Tests: In addition to happy paths, write tests for accessing another user's ID, submitting disallowed fields, exceeding limits, and sending invalid `Content-Type`. Delegate spec-based fuzzing to the `monkey-test` skill (Schemathesis).
4. For reviews, use [review-checklist.md](references/review-checklist.md) and report findings ordered by severity.

If tools are unavailable or network access is restricted, show the exact commands to run and mark them "Not run".

## Decision Tables

### 1. Entry Point -> Steps to Run

| Entry Point / Cue | Steps | Primary References |
|---|---|---|
| "Design an API", "Write an OpenAPI spec" | All Steps 1 -> 6 | All (as applicable) |
| "Add this endpoint", "Write a handler" | 1 -> 2 -> 4 -> 5 -> 6 (Step 3 only for applicable rows) | `http-and-resources`, `api-security`, `layering` |
| "Review this API", PR touches routes / controllers / `openapi.yaml` | 1 -> 6 (check Step 2–5 perspectives via `review-checklist`) | `review-checklist` (plus other references as needed) |
| "Review and fix", "Include fix code" | 1 -> 6 (findings) -> 4 -> 5 (fixes) -> 6 (verify after fix) | `review-checklist`, `api-security`, `layering` |
| "Rename a field", "Change response format", "Create v2" | 1 -> 3 (`evolution`) -> 5 (if implementing) -> 6 (`oasdiff`) | `evolution`, `openapi-and-tooling`, `layering` |
| "Build / receive a webhook" | 1 -> 3 (`webhooks`) -> 4 -> 5 | `webhooks-and-protocols`, `api-security` |
| "GraphQL vs REST?", "Should we use gRPC?" | 1 -> Protocol selection | `webhooks-and-protocols` (selection section) |

### 2. Exposure Scope -> Defaults

| Item | `public` | `partner` | `internal` |
|---|---|---|---|
| Breaking changes | Avoid in principle. Run new version in parallel, announce via `Deprecation` / `Sunset`, monitor usage before retiring | Agree on timeline with consumers first; same notice mechanism as `public` | Allowed with coordination if all callers are known; treat as `partner` if callers are unknown |
| Versioning | Path `/v1`. Consider date-based versioning for large, frequently changing APIs | Path `/v1` | Path `/v1`, or unversioned if all callers can be updated simultaneously |
| Rate limiting | Required (per principal + stricter separate quota for sensitive operations) | Required (per contract) | Recommended (runaway protection) |
| Spec visibility | Public documentation | Restricted to contracted partners | Internal only |
| Authentication | OAuth 2.0 (RFC 9700 compliant). Never protect high-value resources with an API key alone | OAuth client credentials, mTLS | Service-to-service auth (mTLS, workload identity). Never skip auth just because it is internal |

## Output Format

### Design

When asked to design an API, present results in the following order (write to a file if requested, otherwise output directly):

1. Context and assumptions (exposure scope, existing conventions followed, draft versions if any were adopted)
2. Endpoint list
3. Cross-cutting conventions (errors, pagination, idempotency, rate limiting, versioning)
4. Endpoint Security Table
5. OpenAPI specification (if requested, or when designing 3 or more endpoints)
6. Layer assignment and implementation notes
7. Verification steps and results (mark "Not run" if not executed)
8. Open questions / pending decisions

### Review

Use the format in [review-checklist.md](references/review-checklist.md) Section 7: severity (`Critical` / `High` / `Medium` / `Low`), location, issue, rationale (OWASP API ID or RFC section), and recommended fix. If fix code is also requested, include the updated Endpoint Security Table and layer assignment. When combined with `clean-architecture`, place its perspectives (adoption level, dependency direction) in a separate section of the same report.

### Modifying an Existing API

1. Breaking-change assessment and affected consumers
2. Comparison of options (additive change / consumer-side transformation / parallel new version) and recommendation
3. What was implemented (confirming the existing version was not modified)
4. Deprecation and retirement plan (`Deprecation` / `Sunset`, timeline, usage monitoring)
5. Verification (`oasdiff`, tests locking old-version responses) and decisions needed from the user

If asked to implement a breaking change "immediately" in a non-interactive context, do not modify the existing version—implement it additively and leave publication and retirement pending user approval (see [evolution.md](references/evolution.md) Section 4).

## Anti-Patterns (Never Do)

- Change field names, types, status codes, or error codes on a published API without notice or parallel versioning
- Return errors with HTTP `200`, or leak exception messages, stack traces, or SQL in responses
- Bind request bodies directly to domain models or ORM models (mass assignment)
- Check only "is the user logged in" without verifying the object belongs to that principal
- Omit upper bounds on list/search counts or payload sizes
- Put tokens, API keys, or passwords in URL query strings
- Describe `Idempotency-Key` or `RateLimit` headers as finalized standards (both are drafts as of 2026-11)
- Put HTTP status code or header decisions inside the use case or domain layer
- Claim "linted" or "compatibility verified" without actually running Spectral or oasdiff

## Reference Index

| File | Contents |
|---|---|
| [http-and-resources.md](references/http-and-resources.md) | Method properties, URLs and naming, standard methods vs custom operations, `QUERY`, data formats |
| [errors-and-status.md](references/errors-and-status.md) | Status code selection table, RFC 9457, error code design, validation errors |
| [collections-and-async.md](references/collections-and-async.md) | Pagination, filtering/sorting, long-running operations (`202`), bulk operations |
| [reliability.md](references/reliability.md) | `Idempotency-Key`, `ETag` / `If-Match`, rate limiting and headers |
| [evolution.md](references/evolution.md) | Compatible vs breaking changes, versioning strategies, retirement and `Deprecation` / `Sunset` |
| [openapi-and-tooling.md](references/openapi-and-tooling.md) | OpenAPI 3.1 / 3.2, Spectral, oasdiff, Prism, testing |
| [api-security.md](references/api-security.md) | OWASP API Top 10 2023 mitigations, authentication selection, headers/CORS, GraphQL |
| [webhooks-and-protocols.md](references/webhooks-and-protocols.md) | Sending/receiving webhooks, choosing between REST, GraphQL, and gRPC |
| [layering.md](references/layering.md) | Layer responsibilities, centralized error mapping, Python / TypeScript / Go examples |
| [review-checklist.md](references/review-checklist.md) | Review checklist and report output format |
| [assets/openapi-skeleton.yaml](assets/openapi-skeleton.yaml) | OpenAPI 3.1 starter template with Problem Details, cursor pagination, security schemes, `429`, and `RateLimit` (0 findings with Spectral + OWASP ruleset) |
| [assets/spectral.yaml](assets/spectral.yaml) | Example `.spectral.yaml` (OWASP ruleset and how to disable inapplicable rules) |
