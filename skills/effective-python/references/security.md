# Chapter 9: Security (Items 62–68)

Focused on Python-specific API pitfalls and safe alternatives. Pair with general secure-coding guidance for threat modeling (OWASP/CWE), authentication/authorization, web vulnerabilities, and CI permission design.
Grounded in Python's official "Security Considerations" and module warnings, OpenSSF Secure Coding Guide for Python (2026-05), and `requests` documentation.

## Contents
- Quick Reference: Dangerous Patterns and Safe Alternatives
- Item 62: Never `pickle` or `yaml.load` untrusted data
- Item 63: Never use `eval` or `exec`
- Item 64: Pass argument lists to `subprocess`
- Item 65: Set timeouts and verify TLS certificates on network calls
- Item 66: Confine file paths and archive extraction to a base directory
- Item 67: Use `secrets` and KDFs for tokens and passwords
- Item 68: Parameterize SQL and keep secrets out of logs
- Runtime Environment Hardening

## Quick Reference: Dangerous Patterns and Safe Alternatives

| Dangerous Pattern | Risk | Safe Alternative | Typical Severity |
|---|---|---|---|
| `pickle.loads(untrusted)`, `shelve`, `joblib.load`, `torch.load(weights_only=False)` | Arbitrary code execution on load | JSON / msgpack + validation; HMAC signature if internal | Critical |
| `yaml.load(s)` / `yaml.load(s, Loader=yaml.Loader)` | Arbitrary object instantiation | `yaml.safe_load(s)` | Critical |
| `eval(user)` / `exec(user)` | Arbitrary code execution | `ast.literal_eval`, `json.loads`, dedicated parser | Critical |
| `subprocess.run(f"cmd {x}", shell=True)`, `os.system`, `os.popen` | Command injection | `subprocess.run(["cmd", x], check=True)` | Critical (if external input) |
| `requests.get(url)` (no timeout) | Indefinite hang / DoS if peer stalls | `requests.get(url, timeout=(3.05, 27))` | High |
| `verify=False`, `ssl._create_unverified_context()` | Man-in-the-middle (MITM) | Pass CA bundle: `verify="/path/ca.pem"` | High |
| `tar.extractall(dest)` (≤3.13, no `filter=`) | Path traversal, malicious symlinks | `tar.extractall(dest, filter="data")` | High (untrusted archive) |
| `open(base / user_path)` | Reading/writing outside base dir | `resolve()` then check `is_relative_to(base)` | High |
| `random.choice(...)` for tokens | Predictable values | `secrets.token_urlsafe(32)` | High |
| `hashlib.sha256(password)` for storage | Vulnerable to brute force | `hashlib.scrypt` / `argon2-cffi` / `bcrypt` | High |
| `==` for token comparison | Timing side-channel | `secrets.compare_digest` | Medium |
| `tempfile.mktemp()` | TOCTOU race condition | `NamedTemporaryFile` / `mkstemp` / `TemporaryDirectory` | Medium |
| f-string SQL | SQL injection | Parameterized queries | Critical |
| `xml.etree` on untrusted XML | XML bombs on older Expat | Verify Expat ≥2.7.2 or use `defusedxml` | Medium |
| `assert` for authorization | Stripped under `python -O` | `if not ...: raise PermissionError` | High |
| `http.server` in production | Lacks production security hardening | Production WSGI/ASGI server | Medium |

## Item 62: Never `pickle` or `yaml.load` Untrusted Data (Book Item 107)
- Official warning: `pickle` is **not** secure—malicious payloads execute arbitrary code during unpickling. Never unpickle untrusted or tamperable data.
- If used purely for internal caches (same trust boundary), verify write permissions on the storage directory; if tamper detection is needed, sign with `hmac` before writing and verify before loading.
- Note that `multiprocessing.Connection.recv()`, `logging.handlers.SocketHandler`, and `shelve` also use `pickle` internally.
- Interim mitigation when an external format forces temporary `pickle` use: subclass `pickle.Unpickler` and override `find_class` to reject disallowed globals ("Restricting Globals"), then validate the loaded structure. Treat this as defense-in-depth and flag migrating to JSON/etc. under "Needs Decision":
```python
class _NoGlobals(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> NoReturn:
        raise pickle.UnpicklingError(f"global {module}.{name} is forbidden")

data = _NoGlobals(io.BytesIO(raw)).load()     # Allows only built-in containers/primitives
```
- For third-party ML model weights, prefer code-free formats such as `safetensors`.
- Source: https://docs.python.org/3/library/pickle.html

## Item 63: Never Use `eval` or `exec` (Book Item 91)
- Avoid outside developer tools (REPLs, debuggers). For expressions, configs, or literals, use `ast.literal_eval`, `json`, `tomllib`, or a dedicated parser.
- `logging.config.listen()` and `fileConfig` can invoke `eval` on config inputs—never feed them untrusted configs.

## Item 64: Pass Argument Lists to `subprocess` (Book Item 67)
```python
# Don't
subprocess.run(f"convert {src} {dst}", shell=True)

# Do
exe = shutil.which("convert") or "/usr/bin/convert"
subprocess.run([exe, "--", src, dst], check=True, timeout=60, capture_output=True, text=True)
```
- Argument lists bypass the shell so metacharacters are passed literally. If `shell=True` is unavoidable, escape every external argument with `shlex.quote()` and document why.
- Resolve executables to full paths (`shutil.which`); invoke Python itself with `sys.executable`.
- Insert `--` before untrusted arguments on tools that support it to prevent option injection.
- Always pass `timeout=` and `check=True`. Never combine `preexec_fn` with threads. Note that on Windows, `.bat` / `.cmd` files always run through the shell.
- Source: https://docs.python.org/3/library/subprocess.html#security-considerations

## Item 65: Set Timeouts and Verify TLS Certificates
- `requests` has **no default timeout** and will wait indefinitely. Pass `timeout=` on every call or wrap `Session` with a default; use a `(connect, read)` tuple like `(3.05, 27)`. Because `read` timeout is per socket read rather than total request duration, enforce an overall deadline separately when needed.
- `httpx` has a default timeout, but still set it explicitly for your use case. For `urllib`, pass `urlopen(url, timeout=...)`.
- `verify=False` disables all certificate and hostname checks, opening MITM attacks. For internal CAs, pass the CA bundle path (`verify="/path/ca.pem"`)—never silence TLS errors with `verify=False`.
- When fetching user-supplied URLs (webhooks, image fetchers), defend against SSRF: allowlist schemes and hosts, block private/link-local IPs, and restrict redirects.
- Cap response body sizes (stream and abort once the limit is exceeded).
- Retry **only transient failures**: connection errors, timeouts, and HTTP 408, 425, 429, 500, 502, 503, 504 (never other 4xx). Use exponential backoff with jitter, cap retry count and total elapsed time, and honor `Retry-After` on 429/503 (capped at your max wait; fail if it exceeds your budget). Retry non-idempotent operations (like `POST`) only when duplicate execution is safe. Never swallow the final failure. For `requests`, attach `urllib3.util.Retry` via `HTTPAdapter`; for `httpx`, note transport `retries` only covers connection errors—implement a retry loop for HTTP status codes.
- Source: https://requests.readthedocs.io/en/latest/user/advanced/

## Item 66: Confine File Paths and Archive Extraction to a Base Directory
```python
def safe_path(base: Path, user: str) -> Path:
    p = (base / user).resolve()
    if not p.is_relative_to(base.resolve()):          # Python 3.9+
        raise ValueError("path escapes base directory")
    return p

with tarfile.open(archive) as tar:
    tar.extractall(dest, filter="data")              # 3.12+ (and patched 3.8-3.11); default in 3.14+
```
- `resolve()` alone is insufficient; you must verify `is_relative_to(base.resolve())` and watch for symlinks.
- `tarfile`: `filter="data"` blocks path traversal, absolute paths, links escaping `dest`, and device files. For older Python compatibility, check `hasattr(tarfile, "data_filter")`. Because filters do not prevent DoS (disk exhaustion), extract untrusted archives into a fresh temporary directory and cap total bytes and member count.
- `zipfile`: guard against zip bombs by summing `ZipInfo.file_size` and checking member count before extracting.
- Do not use untrusted strings (uploaded filenames, URLs, user IDs) directly as storage filenames—derive safe names via `hashlib.sha256(url.encode()).hexdigest()` and store the original name as metadata (avoids `..`, `/`, NUL bytes, length limits, and case-insensitive collisions). If existing naming conventions are part of a contract, validate the legacy name and fall back to hashing only for unsafe names (`..`, escaping base, NUL, excessive length, reserved names), flagging full-hash migration under "Needs Decision."
- Source: https://docs.python.org/3/library/tarfile.html#extraction-filters

## Item 67: Use `secrets` and KDFs for Tokens and Passwords
- Never use `random` for security-sensitive values (it is predictable). Generate tokens with `secrets.token_urlsafe(32)` (argument is bytes, not characters; 32 bytes is a solid default), `secrets.token_bytes`, or `secrets.choice`.
- Compare tokens and MACs in constant time using `secrets.compare_digest`.
- Hash passwords with a dedicated KDF: `hashlib.scrypt` (stdlib), `argon2-cffi`, or `bcrypt`—never plain SHA-256 or MD5.
- When using MD5/SHA-1 for non-security checksums, pass `usedforsecurity=False` (works on FIPS systems and documents intent).
- For encryption, use high-level APIs from `cryptography` (`Fernet`, `AESGCM`)—never roll your own crypto.
- Sources: https://docs.python.org/3/library/secrets.html, https://docs.python.org/3/library/security_warnings.html

## Item 68: Parameterize SQL and Keep Secrets Out of Logs
```python
cur.execute("SELECT * FROM users WHERE email = ?", (email,))      # sqlite3; psycopg uses %s
```
- Never construct SQL with f-strings, `%`, `.format()`, or `+`. If table/column names must be dynamic, pick them from a strict allowlist. Apply the same rule to raw ORM queries.
- Keep passwords, tokens, API keys, and PII out of logs, exception messages, and `repr` (use `field(repr=False)` on dataclasses).
- Never hardcode secrets in source; load from environment variables or a secret manager, and never commit `.env`.
- Prevent log injection when logging untrusted strings (e.g., use `%r` or structured logging to escape newlines).

## Runtime Environment Hardening
- `python -I` (isolated mode) ignores `PYTHON*` env vars, user site-packages, and omits the script directory from `sys.path`. If `-I` is too strict, use `-P` / `PYTHONSAFEPATH=1`. Never run scripts inside a downloads directory where a stray `json.py` could shadow the stdlib.
- In production environments that do not need Python 3.14's remote debugging (`sys.remote_exec`), disable it with `PYTHON_DISABLE_REMOTE_DEBUG=1`.
- Sources: https://docs.python.org/3/library/security_warnings.html, https://docs.python.org/3/whatsnew/3.14.html
- Reference: OpenSSF Secure Coding Guide for Python (trust boundaries, canonicalization, numbers, sanitization, exceptions, logging, concurrency, randomness) https://openssf.org/blog/2026/05/12/secure-coding-guide-for-python-pyscg-first-release/
