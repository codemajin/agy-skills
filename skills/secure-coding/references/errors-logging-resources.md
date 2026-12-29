# Error Handling, Logging, Resources, and Concurrency

Related: OWASP A10:2025 Mishandling of Exceptional Conditions (new), A09:2025 Security Logging & Alerting Failures / CWE-770 (#25), 755, 636, 209, 532, 117, 400, 362, 367, 190 / ASVS V16, V2

## Contents
1. Fail-Closed Design
2. Error Messages
3. Logging
4. Resource Limits and DoS
5. Race Conditions and TOCTOU
6. Numeric Edge Conditions

---

## 1. Fail-Closed Design

OWASP Top 10:2025 introduced "Mishandling of Exceptional Conditions" as a dedicated category. At its core is **fail-open behavior** — falling back to an insecure state when an error occurs.

```python
# BAD: if the authz service errors out, everyone is allowed
def is_allowed(user, resource):
    try:
        return authz_client.check(user, resource)
    except Exception:
        return True


# GOOD
def is_allowed(user, resource):
    try:
        return authz_client.check(user, resource)
    except Exception:
        logger.exception("authz check failed", extra={"user_id": user.id})
        return False
```
```go
// BAD: discarding the verification error lets invalid tokens proceed
claims, _ := verifyToken(tok)
// GOOD
claims, err := verifyToken(tok)
if err != nil {
    http.Error(w, "unauthorized", http.StatusUnauthorized)
    return
}
```

- Deny access whenever an exception occurs during **authentication, authorization, signature/token verification, input validation, or license/billing checks**.
- Never swallow exceptions (`except: pass`, `catch (e) {}`, `catch (Exception e) { /* ignore */ }`, `rescue => e; nil`). At minimum log them and explicitly decide whether continuing is safe.
- Never ignore error return values (Go `_ = err`, unchecked C return codes, Rust `let _ =` or `.ok()`).
- Never initialize security state to "allowed" (avoid starting with `let authorized = true;` and flipping to `false` on failure).
- **Avoid leaving partial state on failure**: wrap DB mutations in transactions and roll back on error. Release temp files, locks, and connections reliably with `finally` / `defer` / `with` / `using` / RAII.
- Explicitly define behavior when external dependencies (authz service, fraud detection, rate-limit Redis) fail. If availability requires failing open in a specific non-critical check, document the intentional decision in a comment and emit an alert.
- Never use `assert` for security checks (stripped by Python `-O` and C `NDEBUG`).

## 2. Error Messages

- Return only a **generic message and a correlation ID** to users. Never expose stack traces, SQL errors, internal file paths, library versions, config values, or internal hostnames:
  ```python
  @app.errorhandler(Exception)
  def handle(e):
      eid = uuid.uuid4().hex
      logger.exception("unhandled error", extra={"error_id": eid})
      return {"error": "internal_error", "error_id": eid}, 500
  ```
- Disable debug mode in production: Django `DEBUG = True`, Flask `app.run(debug=True)` (Werkzeug debugger allows RCE), Express dev error handlers, Spring Boot `server.error.include-stacktrace=always` or exposed Actuator endpoints, Laravel `APP_DEBUG=true`, ASP.NET `UseDeveloperExceptionPage`, PHP `display_errors=On`.
- Keep authentication errors indistinguishable ("user not found" vs "wrong password" must return the same message).
- 404 vs 403: return 404 when you want to hide whether another user's resource exists.

## 3. Logging

### What to Log
- Authentication successes and failures, MFA events, password changes and resets
- Authorization failures (especially repeated ones)
- Role/permission changes, admin actions, configuration changes
- Access to or export of sensitive data
- Input validation failures (in volume) and rate-limit triggers
- For each event: **when, who (user ID), from where (IP, correlation ID), what resource, what action, and outcome**

### What Never to Log
- Passwords (including failed login attempts), session IDs, access/refresh tokens, API keys, private keys, cookies, `Authorization` headers
- Credit card numbers, bank accounts, national ID numbers, health records, unnecessary personal data
- **Full raw request/response dumps** (headers and bodies contain the above) — never leave debug dumps in production
- Redact sensitive fields at the logging layer (mask structured log fields or allowlist logged fields)

### Log Injection
- Escape newlines (`\r`, `\n`) or use structured JSON logging so user input cannot forge log entries.
- Never pass user values as the log format string (`logger.info("login failed: %s", user_input)`, not `logger.info(user_input)`). Log4Shell occurred because expressions inside logged values were evaluated.

### Alerting
- Logs are useless if nobody watches them. Alert on suspicious patterns (login failure spikes, repeated authz failures, anomalous admin actions).
- Store audit logs in tamper-resistant storage (append-only storage, separate account).

## 4. Resource Limits and DoS

CWE-770 (Allocation of Resources Without Limits or Throttling) is #25 in CWE Top 25. **Cap everything whose size or count can be influenced externally.**

| Target | Examples |
|---|---|
| Request body | Express `express.json({ limit: "100kb" })`, Go `http.MaxBytesReader`, Django `DATA_UPLOAD_MAX_MEMORY_SIZE`, nginx `client_max_body_size`, Spring `spring.servlet.multipart.max-file-size` |
| Pagination | Cap `limit` (e.g., `min(limit, 100)`). Never expose unbounded "fetch all" endpoints |
| Arrays / counts | Bulk operation ID count, JSON array length, nesting depth, GraphQL query depth & complexity |
| Uploads | File size, file count, decompressed size (zip bomb), image pixel dimensions (decompression bomb; Pillow `MAX_IMAGE_PIXELS`) |
| Regex | Input length, linear-time engine (→ ReDoS in `injection-and-input.md`) |
| Memory allocation | Validate bounds before `make([]byte, n)`, `new byte[n]`, `malloc(n)`, `"x" * n` |
| Compute cost | Input length for bcrypt/Argon2, crypto iteration counts, image/video transcoding, PDF generation |
| LLM | `max_tokens`, per-user token budgets, agent loop limits (→ `llm-applications.md`) |

- **Always set timeouts.** Many HTTP clients have no timeout by default:
  - Python `requests`: `requests.get(url, timeout=(3.05, 10))` (waits forever if omitted). `httpx` defaults to 5s.
  - Go: `http.DefaultClient` has no timeout — use `&http.Client{Timeout: 10 * time.Second}`. On servers, set `http.Server{ReadHeaderTimeout: 5 * time.Second, ReadTimeout: ..., WriteTimeout: ..., IdleTimeout: ...}` (`http.ListenAndServe` is vulnerable to Slowloris).
  - Node: pass `AbortSignal.timeout(10_000)` to `fetch`.
  - Java: `HttpClient.newBuilder().connectTimeout(...)` and `HttpRequest.timeout(...)`.
  - DB: statement timeouts and connection pool acquisition timeouts.
- **Rate-limit** login, password reset, OTP verification, registration, email/SMS sending, expensive searches/exports, and LLM calls — by both IP and account.
- Prevent resource leaks (files, sockets, DB connections, goroutines/threads, event listeners) using `with`, `defer`, `using`, try-with-resources, RAII.
- Never spawn unbounded concurrent async tasks proportional to external input — bound concurrency with a semaphore or worker pool.
- Ensure language/framework hash-collision protections (hash randomization) remain enabled.

## 5. Race Conditions and TOCTOU

If state changes between Check and Use, the check becomes meaningless.

```python
# BAD: another request can interleave between reading balance and saving (double spend)
acct = Account.objects.get(id=aid)
if acct.balance >= amount:
    acct.balance -= amount
    acct.save()
# GOOD: conditional atomic update
updated = Account.objects.filter(id=aid, balance__gte=amount).update(balance=F("balance") - amount)
if updated == 0:
    raise InsufficientFunds()
# GOOD: row-level lock
with transaction.atomic():
    acct = Account.objects.select_for_update().get(id=aid)
    ...
```
- Protect coupon redemption, inventory reservation, invite codes, single-use tokens, and duplicate likes with DB unique constraints, conditional updates, or row locks.
- Use **idempotency keys** for payments, transfers, and other critical mutations.
- **Files**:
  - Create atomically with `open(path, O_CREAT | O_EXCL)` (Python `open(path, "x")`) rather than checking existence then creating.
  - Create temp files with `tempfile.mkstemp` / `NamedTemporaryFile`, `os.CreateTemp`, `Files.createTempFile`, or `mktemp` (shell) — never predictable names in `/tmp`. Python's `tempfile.mktemp()` is deprecated.
  - Inspect open file descriptors (`fstat`) rather than checking a path and then opening it.
  - Set permissions at creation time (`os.open(path, flags, 0o600)`, `umask`), not via `chmod` afterward.
- Synchronize shared mutable state across threads/goroutines with locks, atomics, or channels. Test Go code with `-race`.

## 6. Numeric Edge Conditions

- **Integer overflow**: Check monetary amounts, quantities, and sizes (especially `count * size` for allocations/buffers). Use `__builtin_mul_overflow` in C/C++, `checked_mul` in Rust, `Math.multiplyExact` in Java.
- **Signedness**: Reject values < 0 where negatives are invalid (quantities, amounts, indices, lengths). Watch signed-to-unsigned conversions.
- **Floating point**: Never use `float`/`double` for money (use `Decimal`, `BigDecimal`, or integer minor currency units). `NaN` makes every comparison `false`, bypassing `if (x > max) reject` — validate with `isfinite`.
- **NULL / None / undefined**: Define behavior for missing fields in external data; do not crash with null dereferences (CWE-476).
- **Type confusion**: Loose equality (`==` in JS and PHP) treats `"0" == false` or `"0e123" == "0e456"` as true. Always use strict equality (`===`, `hash_equals`).
