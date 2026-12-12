# Authorization, Authentication, Sessions, and Tokens

Related: OWASP A01:2025 Broken Access Control, A07:2025 Authentication Failures / CWE-862 (#4), 863, 284, 639, 306, 287, 384, 915 / ASVS V6, V7, V8, V9, V10 / OWASP API Security Top 10 2023 (API1 BOLA, API3 BOPLA, API5 BFLA)

## Contents
1. Authorization (Highest Priority)
2. Authentication
3. Password Storage
4. Session Management
5. JWT
6. OAuth 2.0 / OIDC
7. API Keys

---

## 1. Authorization

Five authorization-related weaknesses appear in CWE Top 25 (2025), and Missing Authorization (CWE-862) rose to #4. This is the single most commonly omitted safeguard when AI generates CRUD endpoints.

### 1.1 Principles
- Enforce authorization **server-side on every request**. Hiding UI buttons or guarding frontend routes is not authorization.
- **Default to deny.** New endpoints should be inaccessible until explicitly allowed. Place authentication middleware across the router globally and explicitly exempt public routes (never the reverse).
- **Centralize authorization logic** (policy objects, middleware, decorators, Casbin / OPA / Cerbos / Pundit / CanCanCan / django-guardian / Spring `@PreAuthorize`). Avoid scattering ad-hoc `if` checks across handlers.
- Hard-to-guess IDs (UUIDs) are not a substitute for authorization.

### 1.2 Object-Level Authorization (IDOR / BOLA)
Check not only "is the user logged in?" but also **"does this object belong to this user (or tenant)?"** The safest approach is to **include ownership directly in the query condition**, since post-fetch `if` checks are easy to forget.

```python
# BAD: any logged-in user can view any order
@login_required
def order_detail(request, order_id):
    order = Order.objects.get(id=order_id)
# GOOD
@login_required
def order_detail(request, order_id):
    order = get_object_or_404(Order, id=order_id, owner=request.user)
```
```javascript
// BAD
const order = await prisma.order.findUnique({ where: { id } });
// GOOD
const order = await prisma.order.findFirst({ where: { id, userId: req.user.id } });
if (!order) return res.status(404).end();   // 404 instead of 403 avoids leaking resource existence
```
```ruby
# BAD: Order.find(params[:id])
@order = current_user.orders.find(params[:id])   # GOOD
```
- Apply the same check on updates and deletes (`UPDATE ... WHERE id = ? AND owner_id = ?`).
- **Nested resources**: For `/projects/{pid}/tasks/{tid}`, verify both that `tid` belongs to `pid` and that the user has access to `pid`.
- **Multi-tenancy**: Include `tenant_id` in every query. Enforce via repository-layer filters, ORM global scopes, or PostgreSQL Row-Level Security (RLS) so it cannot be forgotten. Always derive `tenant_id` from the authenticated session/token, never from request parameters.
- **Bulk operations**: For `ids=[1,2,3]`, verify authorization on every ID.
- Apply the same checks to file downloads, exports, webhook configs, GraphQL resolvers (per nested field), and WebSocket messages.

### 1.3 Property-Level Authorization (Mass Assignment / BOPLA)
```python
# BAD
user = User(**request.json)              # allows overwriting role, is_admin, etc.
user.update(**request.json)
# GOOD: allowlist updatable fields
class ProfileUpdate(BaseModel):
    display_name: str = Field(max_length=50)
    bio: str = Field(max_length=500)
data = ProfileUpdate.model_validate(request.json)
```
- Rails: `params.require(:user).permit(:name, :bio)` (never `permit!`).
- Django REST Framework: explicitly list `fields` and `read_only_fields` on serializers (avoid `fields = "__all__"`).
- Spring: never bind `@RequestBody` directly to an entity; use a DTO.
- Node: never do `Object.assign(user, req.body)` or `Model.update(req.body)`.
- High-value target fields: `role`, `is_admin`, `is_staff`, `permissions`, `owner_id`, `user_id`, `tenant_id`, `email_verified`, `price`, `balance`, `status`.
- **Filter responses with DTOs too.** Serializing entities directly leaks password hashes, internal flags, or other users' emails.

### 1.4 Function-Level Authorization (BFLA)
- Verify admin APIs enforce role checks.
- Ensure checks cannot be bypassed by changing HTTP methods (GET → PUT/DELETE) or path representations (`/admin` → `/Admin`, `/admin/`, `/admin;x`, `/api/v1/admin` → `/api/v2/admin`).
- Next.js: **Each Server Action and Route Handler is a public endpoint** — enforce authorization inside each one, never solely in middleware (CVE-2025-29927 allowed middleware bypass).
- GraphQL: Authorize every mutation and field. Disable introspection in production.

### 1.5 Business Logic
- Reject negative quantities/amounts, zero totals where invalid, and values exceeding upper bounds.
- Prevent workflow step skipping (calling a confirmation endpoint before payment). Enforce state transitions server-side.
- Prevent duplicate coupon/point redemption and race conditions (see `errors-logging-resources.md`).
- Never accept prices or totals from the client; calculate them server-side.

## 2. Authentication

- **Do not roll your own.** Use proven framework auth or an IdP (OIDC): Django auth, Devise, Spring Security, ASP.NET Core Identity, Auth.js, Better Auth, Keycloak, Auth0, Cognito, Entra ID, etc.
- Require authentication — and **re-authentication (step-up)** — for sensitive actions (changing password/email, disabling MFA, payments, admin actions). Require the current password when changing passwords.
- **Prevent user enumeration**: Use a uniform login error ("Invalid email or password"). Return uniform responses for password reset and registration ("If an account exists, an email has been sent"). Perform dummy hash verification for nonexistent users to avoid timing differences.
- **Prevent brute force**: Rate-limit by both IP and account, apply progressive delays, and check against breached password lists. Be cautious with hard account lockouts, which can be abused for DoS against other users.
- MFA: Prefer TOTP or WebAuthn/passkeys. SMS is vulnerable to SIM swapping. Hash recovery codes before storing. Rate-limit OTP verification.
- Password policy (NIST SP 800-63B): minimum 8 characters (15 without MFA), allow at least 64 characters, do not enforce arbitrary character-class rules or periodic rotation, reject known-breached passwords, and allow pasting.
- **Password reset**:
  - Generate tokens with a CSPRNG (≥ 128 bits), single-use, short-lived (≤ 1 hour), and **store hashed in the DB**.
  - Never build the reset URL hostname from the `Host` header (Host header injection steals tokens); use a configured base URL.
  - Invalidate existing sessions after a password reset.
- Do not trust an email address until it is verified (especially important for OAuth account linking).

## 3. Password Storage

| Algorithm | Recommended Minimum Parameters | When to Use |
|---|---|---|
| **Argon2id** | m=19 MiB (19456 KiB), t=2, p=1 (or m=46 MiB, t=1, p=1) | First choice |
| scrypt | N=2^17, r=8, p=1 | When Argon2id is unavailable |
| bcrypt | cost ≥ 10 (prefer 12). **Truncates input at 72 bytes** | Legacy compatibility |
| PBKDF2-HMAC-SHA256 | 600,000 iterations | When FIPS 140 compliance is required |

```python
from argon2 import PasswordHasher          # argon2-cffi
ph = PasswordHasher()                      # defaults meet OWASP recommendations
hash_ = ph.hash(password)
ph.verify(hash_, password)                 # raises on mismatch
if ph.check_needs_rehash(hash_): ...       # rehash when parameters are upgraded
```
- General-purpose hashes (MD5, SHA-1, SHA-256) are **never acceptable** for passwords, even salted (GPUs crack them rapidly).
- Let the library generate and manage salts automatically.
- If using a pepper, store it separately from the DB (KMS, HSM, or secret manager).
- Verify passwords with the library's `verify` function (constant-time comparison).
- Libraries by language: Python `argon2-cffi` / `bcrypt` / Django `Argon2PasswordHasher`; Node `argon2` / `bcrypt`; Go `golang.org/x/crypto/argon2` (requires manual PHC encoding) / `bcrypt`; Java Spring Security `Argon2PasswordEncoder` / `BCryptPasswordEncoder`; PHP `password_hash($p, PASSWORD_ARGON2ID)`; Ruby `bcrypt` / `argon2`; .NET ASP.NET Core Identity `PasswordHasher` (PBKDF2).

## 4. Session Management

- Generate session IDs using framework facilities (CSPRNG, ≥ 128 bits).
- **Regenerate the session ID on login and privilege changes** (prevents session fixation): Django `login()` does this automatically; Express `req.session.regenerate()`; PHP `session_regenerate_id(true)`; Rails `reset_session`; Spring Security enables it by default.
- Destroy the session server-side on logout (do not merely clear the cookie).
- Enforce both idle and absolute timeouts.
- Never place session IDs or tokens in URLs (leaked via logs, `Referer`, and browser history).
- See `web-frontend.md` for cookie attributes.
- Invalidate other sessions for a user upon password change or account deactivation.

## 5. JWT

(RFC 8725 JWT Best Current Practices)

```python
# BAD
jwt.decode(token, options={"verify_signature": False})
jwt.decode(token, key)                         # fails in PyJWT 2+, but lingers in older code
# GOOD
claims = jwt.decode(token, public_key, algorithms=["RS256"],
                    audience="https://api.example.com", issuer="https://auth.example.com",
                    options={"require": ["exp", "iss", "aud", "sub"]})
```
```javascript
// BAD: jwt.decode() does not verify signatures
const payload = jwt.decode(token);
// GOOD
const payload = jwt.verify(token, publicKey, { algorithms: ["RS256"], audience: AUD, issuer: ISS });
// jose
const { payload } = await jwtVerify(token, JWKS, { algorithms: ["RS256"], audience: AUD, issuer: ISS });
```
- **Pin allowed algorithms via an allowlist.** Never trust the token's `alg` header. Reject `none`. Pin algorithms per key to prevent RS256 → HS256 **key confusion** (treating an RSA public key as an HMAC secret).
- **Always verify signatures.** Watch out for confusing `decode` with `verify` (many libraries' `decode` skips verification).
- Validate `exp`, `nbf`, `iss`, and `aud`. Keep clock skew leeway small (tens of seconds).
- Distinguish token types via `typ` or claims (never accept an ID token as an access token, or a refresh token at an API endpoint).
- HS256 keys must be ≥ 256 bits of random bytes (strings like `"secret"` or passwords are brute-forceable).
- Never trust `kid` directly (using it in file paths or SQL causes path traversal or SQLi). Never fetch keys from `jku` or `x5u` URLs in the token (use a fixed JWKS URL).
- JWTs are hard to revoke. Keep access tokens short-lived (5–15 minutes) paired with rotating refresh tokens (with reuse detection). If immediate revocation on logout or role change is required, combine with a revocation list or server-side sessions.
- JWT payloads are Base64URL-encoded, not encrypted — never put secrets or sensitive data in them.
- In browsers, store tokens in `HttpOnly` cookies.

## 6. OAuth 2.0 / OIDC

(RFC 9700 OAuth 2.0 Security Best Current Practice)

- Use **Authorization Code Flow + PKCE (`S256`)**, including for SPAs and mobile apps. Never use Implicit or Resource Owner Password Credentials flows.
- Use `state` to prevent CSRF (store in session and verify on callback). Use `nonce` in OIDC.
- Match `redirect_uri` by **exact match** against pre-registered values (no wildcards or prefix matching).
- Validate ID tokens: signature, `iss`, `aud` (your `client_id`), `exp`, and `nonce`.
- On API servers, verify the access token's `aud` matches your API (reject tokens minted for other services).
- Request minimal scopes.
- Never embed `client_secret` in frontends or mobile apps (public clients use PKCE).
- When auto-linking a local account by email from an external IdP, check `email_verified`. Prefer keying by `sub` + `iss`.
- Use established libraries (Authlib, oauthlib, openid-client, Spring Security OAuth2, `golang.org/x/oauth2` + `coreos/go-oidc`, Microsoft.Identity.Web, OmniAuth).

## 7. API Keys

- Generate with a CSPRNG and **store hashed** (SHA-256 is sufficient since high-entropy keys do not need slow hashing). Add a distinct prefix (e.g., `sk_live_`) so secret scanners can detect leaks.
- Display the raw key only once at creation time.
- Support scopes, expiration, rotation, and revocation.
- Require keys in headers, never query strings.
- Compare keys in constant time.
