# Security Review Checklist

Categorized checklist for Review mode, aligned with OWASP ASVS 5.0 chapters. Use only the chapters relevant to the code under review. See the referenced files in parentheses for details on each item.

## 0. Context Gathering
- [ ] Enumerated all entry points (routes, handlers, CLI, jobs, queue consumers, Server Actions, GraphQL resolvers, WebSockets)
- [ ] Identified the caller for each entry point (unauthenticated user, authenticated user, admin, internal service)
- [ ] Mapped untrusted inputs (sources) and dangerous sinks
- [ ] For diff reviews: checked for changes that weaken existing defenses (removed checks, relaxed conditions, swallowed exceptions, disabled security settings)

## V1 Encoding and Sanitization (`injection-and-input.md`, `web-frontend.md`)
- [ ] SQL / NoSQL queries are parameterized; identifiers are selected from an allowlist
- [ ] OS commands run via argument arrays without a shell; argument injection (leading `-`) is prevented
- [ ] HTML output uses auto-escaping; escape hatches (`|safe`, `dangerouslySetInnerHTML`, `v-html`, `html_safe`, `Html.Raw`, etc.) receive only trusted or sanitized values
- [ ] URL schemes in `href` / `src` are validated against an allowlist
- [ ] User input is never passed to `eval` or into template strings themselves
- [ ] Logs, HTTP headers, email headers, and CSV outputs handle newlines and formula prefixes safely

## V2 Validation and Business Logic (`injection-and-input.md`, `errors-logging-resources.md`)
- [ ] Inputs are validated server-side with allowlists (type, length, range, format)
- [ ] Critical values (prices, totals, permissions) are not accepted from the client
- [ ] Negative numbers, zero (where invalid), and excessively large values are rejected
- [ ] Workflow order and state transitions are enforced server-side
- [ ] Double submission and race conditions (balances, inventory, coupons, single-use tokens) are prevented with atomic operations or locks

## V3 Web Frontend (`web-frontend.md`)
- [ ] CSP (nonce/hash-based), `X-Content-Type-Options`, `frame-ancestors`, and HSTS are configured
- [ ] Cookies set `Secure`, `HttpOnly`, and `SameSite`
- [ ] CORS uses an exact-match allowlist, never reflects `Origin`, and never allows `null`
- [ ] `postMessage` receivers validate `event.origin`
- [ ] Redirect targets are validated (no open redirects)

## V4 API and Web Services
- [ ] State-changing operations do not use GET
- [ ] CSRF protection is enabled (or authentication does not rely on cookies)
- [ ] `Content-Type` is strictly validated
- [ ] GraphQL enforces query depth/complexity limits, per-field authorization, and disables introspection in production
- [ ] Responses use DTOs to return only necessary fields

## V5 File Handling (`injection-and-input.md`, `web-frontend.md`)
- [ ] User input is not used in file paths — or is canonicalized and verified to stay within the base directory
- [ ] Archive extraction validates entry paths and enforces total size and file count limits
- [ ] File uploads validate extensions via allowlist, use server-generated filenames, store outside web root, cap size, and serve with `Content-Disposition` and `nosniff`
- [ ] XML parsers disable DTDs and external entities

## V6 Authentication (`auth-and-access-control.md`)
- [ ] Sensitive features require authentication (CWE-306)
- [ ] Passwords are hashed with Argon2id / scrypt / bcrypt / PBKDF2
- [ ] Login and password reset responses do not reveal whether a user exists
- [ ] Login, password reset, and OTP verification are rate-limited
- [ ] Password reset tokens are CSPRNG-generated, single-use, short-lived, and stored hashed; reset URLs are not built from the `Host` header
- [ ] Re-authentication is required for sensitive operations

## V7 Session Management (`auth-and-access-control.md`)
- [ ] Session IDs are regenerated on login and privilege changes
- [ ] Sessions are destroyed server-side on logout
- [ ] Both idle and absolute timeouts are enforced
- [ ] Session IDs and tokens never appear in URLs

## V8 Authorization (`auth-and-access-control.md`) — Highest Priority
- [ ] Every entry point enforces server-side authorization and defaults to deny
- [ ] **Object-level authorization**: fetch/update/delete by ID includes owner or tenant in the query condition (IDOR / BOLA, CWE-639)
- [ ] **Property-level authorization**: request bodies are not bound wholesale to models; updatable fields are allowlisted (mass assignment)
- [ ] **Function-level authorization**: admin endpoints check roles and cannot be bypassed by altering HTTP method or path formatting
- [ ] Multi-tenancy: tenant ID comes from authenticated credentials and is applied to every query
- [ ] Nested resources, bulk actions, exports, and file downloads all enforce authorization

## V9 Self-Contained Tokens (`auth-and-access-control.md`)
- [ ] JWT signatures are verified (not just `decode`)
- [ ] Allowed algorithms are pinned via allowlist (preventing `none` and key confusion)
- [ ] `exp`, `iss`, and `aud` are verified; token types are distinguished
- [ ] `kid`, `jku`, and `x5u` are not trusted
- [ ] HMAC keys are sufficiently random and long (≥ 256 bits)

## V10 OAuth / OIDC (`auth-and-access-control.md`)
- [ ] Uses Authorization Code Flow + PKCE
- [ ] Validates `state` (and `nonce` for OIDC)
- [ ] Matches `redirect_uri` by exact match
- [ ] Validates `aud` on both ID tokens and access tokens

## V11 Cryptography (`crypto-and-secrets.md`)
- [ ] No custom crypto; uses AEAD (AES-GCM, ChaCha20-Poly1305); no ECB or unauthenticated CBC
- [ ] Nonces/IVs are never reused and never hardcoded
- [ ] Security-sensitive randomness uses a CSPRNG
- [ ] Secrets are compared in constant time
- [ ] MD5 / SHA-1 are not used for security purposes

## V12 Communications Security (`crypto-and-secrets.md`)
- [ ] TLS certificate verification is never disabled (`verify=False`, `InsecureSkipVerify`, `rejectUnauthorized: false`, etc.)
- [ ] Sensitive data is not transmitted over plaintext HTTP

## V13 Configuration (`crypto-and-secrets.md`, `supply-chain-and-ci.md`)
- [ ] No secrets in code, config files, Dockerfiles, or client-side code; missing required secrets fail startup
- [ ] Debug mode and stack trace display are disabled in production
- [ ] Unnecessary endpoints (Actuator, admin panels, debug routes) are not exposed
- [ ] Dependencies exist, are pinned in lockfiles, and have no known vulnerabilities
- [ ] CI actions are pinned by commit SHA, use minimal `permissions`, and do not interpolate `${{ }}` directly into `run:`
- [ ] Containers do not run as root

## V14 Data Protection (`crypto-and-secrets.md`)
- [ ] Responses and logs do not leak unnecessary data (password hashes, tokens, personal data)
- [ ] Sensitive data is not placed in URL query strings
- [ ] Sensitive responses set `Cache-Control: no-store`

## V15 Secure Coding and Architecture (`injection-and-input.md`, `languages.md`)
- [ ] Untrusted data is never passed to type-preserving deserializers (`pickle`, `ObjectInputStream`, `BinaryFormatter`, `yaml.load`, `unserialize`, `Marshal.load`)
- [ ] Server-side URL fetching defends against SSRF (scheme, resolved IP, redirects, cloud metadata)
- [ ] Prototype pollution (JS) and unsafe dynamic dispatch (`getattr`, `send`, `constantize`) are prevented
- [ ] External calls have timeouts; input sizes, counts, and nesting depths are capped
- [ ] In memory-unsafe languages: buffer bounds, integer overflows, and use-after-free are checked; hardening flags are enabled

## V16 Logging and Error Handling (`errors-logging-resources.md`)
- [ ] Errors in authentication, authorization, or validation fail closed (deny)
- [ ] Exceptions are not swallowed; error return values are not ignored
- [ ] User-facing errors are generic and expose no internal details
- [ ] Security events (authn, authz failures, privilege changes, admin actions) are logged
- [ ] Logs contain no secrets or personal data and defend against log injection

## LLM / Agents (`llm-applications.md`)
- [ ] LLM outputs are treated as untrusted input (escaped, parameterized, schema-validated)
- [ ] Tool execution is authorized server-side under the end user's permissions
- [ ] Sensitive data access, untrusted content, and external transmission are not combined simultaneously
- [ ] High-impact actions require human approval
- [ ] RAG retrieval filters by user permissions at query time
- [ ] System prompts contain no secrets
- [ ] Token counts, loop iterations, and costs are capped
