# Chapter 7: Security (Items 36–41)

This chapter covers FastAPI-specific security patterns. Pair with `secure-coding` for general vulnerabilities (injection, SSRF, authorization architecture) and `web-api-design` for per-endpoint auth and rate/size limit design.

## Contents
1. Item 36: Hash passwords with `pwdlib` (Argon2) and handle JWTs with `PyJWT`
2. Item 37: Return 401 + `WWW-Authenticate` for auth failures; enforce authorization in dependencies
3. Item 38: Explicitly enumerate CORS origins
4. Item 39: Do not over-trust `Host` and forwarded headers
5. Item 40: Keep body-size limits and `strict_content_type` enabled
6. Item 41: Hiding docs does not secure an API

---

## Item 36: Hash passwords with `pwdlib` (Argon2) and handle JWTs with `PyJWT`

```python
from datetime import UTC, datetime, timedelta
import jwt                                       # PyJWT (uv add pyjwt)
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash                  # uv add "pwdlib[argon2]"

password_hash = PasswordHash.recommended()       # Argon2
DUMMY_HASH = password_hash.hash("dummypassword")

def authenticate(session: Session, email: str, password: str) -> User | None:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        password_hash.verify(password, DUMMY_HASH)   # Constant-time path to prevent user enumeration
        return None
    if not password_hash.verify(password, user.hashed_password):
        return None
    return user

def create_access_token(sub: str, settings: Settings) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_minutes)   # e.g., 30 min
    return jwt.encode(
        {"sub": sub, "exp": expire},
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )

def decode_token(token: str, settings: Settings) -> dict:
    return jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        algorithms=["HS256"],  # Always specify allowed algorithms
    )
```
- Avoid: `python-jose` (`FA010`), `passlib` for new hashes (`FA011`), and `datetime.utcnow()` (naive datetime).
- Enforce both minimum (e.g., 12) and maximum (e.g., 128) password lengths via `Field(min_length=..., max_length=...)` to prevent hashing DoS on huge inputs.
- HS256 signing keys must be at least 32 bytes; shorter keys trigger PyJWT's `InsecureKeyLengthWarning` (including in tests).

### Migrating from `passlib` (bcrypt)
Keep verifying existing bcrypt hashes and transparently upgrade to Argon2 on successful login. Requires `pwdlib[argon2,bcrypt]` (importing `BcryptHasher` without `bcrypt` raises `HasherNotAvailable`).
```python
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

password_hash = PasswordHash((Argon2Hasher(), BcryptHasher()))   # First hashes new passwords; rest verify legacy

ok, new_hash = password_hash.verify_and_update(password, user.hashed_password)
if ok and new_hash is not None:          # Legacy hash matched -> re-save as Argon2
    user.hashed_password = new_hash
    session.add(user); session.commit()
```
(Verified `$2b$` -> `$argon2id$` upgrade on pwdlib 0.3.1.)
- If `bcrypt` is not installed, `from pwdlib.hashers.bcrypt import BcryptHasher` raises `HasherNotAvailable` (not `ImportError`). In environments with legacy hashes, let startup fail loudly so the missing extra is caught immediately.
- Hashes that match no configured hasher raise `UnknownHashError` in `verify` / `verify_and_update`. Catch it and treat it as authentication failure (`401`), not `500`.
- If `bcrypt` cannot be installed in a test environment, skip legacy-migration tests with `pytest.importorskip` and report them as not run.
- Generate keys with `openssl rand -hex 32` and load from environment variables / secret management; never hardcode or reuse example keys (`FA019`).
- Always pass `algorithms=[...]` to `jwt.decode` (`FA020`).
- JWTs are signed, not encrypted—never store secrets in claims. Make `sub` globally unique within the app (prefix if multiple principal types exist, e.g., `user:42`).
- Avoid long-lived access tokens (e.g., 30 days). See `secure-coding` / `web-api-design` for refresh tokens and revocation.

Source: https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/

## Item 37: Return 401 + `WWW-Authenticate` for auth failures; enforce authorization in dependencies

```python
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")

def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: SessionDep,
    settings: SettingsDep,
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token, settings)
    except InvalidTokenError:
        raise credentials_error from None
    user = session.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise credentials_error
    return user

CurrentUser = Annotated[User, Depends(get_current_user)]

def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    return user

admin_router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])
```
- `401` means unauthenticated ("who are you?"); `403` means unauthorized ("you lack permission"). Since 0.122, FastAPI's built-in security classes return `401` on missing credentials.
- Login errors must not distinguish between unknown user and wrong password. Registration endpoints returning `409 Conflict` for existing emails also reveal account existence; if enumeration prevention is required, return a uniform response (e.g., `202`) and continue via email verification. Confirm requirements with the user and consult `secure-coding` / `web-api-design`.
- Place per-resource authorization (ownership checks) in dependencies (Item 20).
- For fine-grained permissions, OAuth2 scopes (`Security(get_current_user, scopes=["items:write"])`) are also available.
- WebSockets support security dependencies starting in 0.144+.

Sources: https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/, release notes 0.122/0.144

## Item 38: Explicitly enumerate CORS origins

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,          # ["https://app.example.com"]
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```
- Never combine `allow_credentials=True` with `"*"` in `allow_origins`, `allow_methods`, or `allow_headers` (`FA012`).
- Defaults are restrictive (GET only, no headers, no credentials, `max_age=600`).
- Never set `"*"` just to silence a CORS error—list the required origins in configuration instead.
- Add `CORSMiddleware` last so it wraps outermost (Item 31).

Source: https://fastapi.tiangolo.com/tutorial/cors/

## Item 39: Do not over-trust `Host` and forwarded headers

- For public services, add `TrustedHostMiddleware(allowed_hosts=["example.com", "*.example.com"])` to reject invalid `Host` headers with `400`.
- Behind a reverse proxy, pass `fastapi run --forwarded-allow-ips="<proxy-ip>"` (plus `--proxy-headers` if needed in Docker CMD). Only use `"*"` when the app is guaranteed unreachable except through the proxy; otherwise clients can spoof `X-Forwarded-For`, breaking IP-based controls and logs.
- Handle HTTPS redirects at the proxy by default; use `HTTPSRedirectMiddleware` only if the app itself must enforce it.

Sources: https://fastapi.tiangolo.com/advanced/behind-a-proxy/, https://fastapi.tiangolo.com/advanced/middleware/

## Item 40: Keep body-size limits and `strict_content_type` enabled

**Request body size**: ASGI servers like Uvicorn do not enforce a body-size limit. Enforce it at two layers:
1. Reverse proxy (e.g., nginx `client_max_body_size`).
2. Application: Starlette 1.6+ `RequestBodyLimitMiddleware` (returns `413` on overflow). FastAPI 0.162's `FastAPI()` / `APIRouter` do not expose a `max_body_size` parameter, so attach the middleware directly:
```python
from starlette.middleware.body_limit import RequestBodyLimitMiddleware
app.add_middleware(RequestBodyLimitMiddleware, max_body_size=1024 * 1024)   # 1 MiB
```
- If the app has upload endpoints, either size the global limit appropriately or offload large uploads to a dedicated upload service (e.g., presigned URLs directly to object storage).
- Forms default to `request.form(max_files=1000, max_fields=1000, max_part_size=1MiB)`. File parts spool to temporary storage and are not capped by `max_part_size`.
- Starlette < 1.3.1 has a DoS vulnerability (CVE-2026-54283) where urlencoded form limits are bypassed—upgrade.
- Remember that Python 3.10 resolves Starlette <= 1.7 (Item 1); verify Starlette >= 1.6 before using `RequestBodyLimitMiddleware`.

**`strict_content_type`** (0.132+, enabled by default): Rejects JSON bodies lacking `Content-Type: application/json` with `422`. Because credential-less `fetch()` without a JSON `Content-Type` skips CORS preflight, this protects unauthenticated local/internal APIs from CSRF-like cross-origin attacks. Only set `FastAPI(strict_content_type=False)` (`FA014`) when legacy clients cannot send `Content-Type` AND the API is protected by authentication.

Sources: https://www.starlette.dev/requests/, Starlette release notes 1.3.1/1.6.0, https://fastapi.tiangolo.com/advanced/strict-content-type/ (verified 413 and 422 on FastAPI 0.162.2 / Starlette 1.10.0)

## Item 41: Hiding docs does not secure an API

Setting `openapi_url=None` disables `/docs`, `/redoc`, and `/openapi.json`, but all endpoints remain reachable. Real security comes from input/output schema separation, dependency-based auth/authz, password hashing, and scopes. For internal APIs where reducing surface exposure is still desirable, toggle it via an environment variable:
```python
class Settings(BaseSettings):
    openapi_url: str | None = "/openapi.json"     # Set OPENAPI_URL= empty in prod
app = FastAPI(openapi_url=settings.openapi_url)
```
Source: https://fastapi.tiangolo.com/how-to/conditional-openapi/
