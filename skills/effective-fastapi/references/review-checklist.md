# Review Checklist (By Severity)

During a review, work top-to-bottom through this checklist and cite the item number on every finding. For items with a `scripts/check_fastapi.py` rule ID (`FAxxx`), run the script first to catch them automatically, then inspect the remaining items manually.

## Severity Criteria
| Severity | Criteria |
|---|---|
| Critical | Immediate exploitation, data leak, or outage risk (hardcoded/committed secrets, missing authentication, sensitive fields leaked in responses) |
| High | High likelihood of production outage or vulnerability (blocking the event loop, swallowed exceptions, misconfigured CORS, removed APIs) |
| Medium | Breaks on upgrades or causes operational issues (deprecated APIs, startup `create_all`, missing limits) |
| Low | Maintainability and idioms (`Annotated`, `Ellipsis`, model separation) |

Use the script's severities as the baseline. Script `high` maps to either Critical or High—elevate hardcoded secrets (`FA019`) and sensitive data exposure to Critical. When adjusting severity based on context, state why (e.g., `strict_content_type=False` on a public API -> High).

## Critical
- [ ] No secrets (JWT keys, DB passwords, API keys) in code, committed `.env`, or Dockerfile — Items 7, 36 (`FA019`). If found, report only the location without quoting the value, and recommend rotation
- [ ] No models containing password hashes or internal flags are returned in responses — Item 12
- [ ] Endpoints requiring authentication have `CurrentUser` or equivalent dependencies (including router-level) — Item 37
- [ ] Resource ownership checks exist (cannot read/modify another user's ID) — Item 20
- [ ] Input models do not accept `id`, `is_admin`, `owner_id`, etc. (mass assignment) — Item 12

## High
- [ ] No blocking calls or sync ORM calls inside `async def` — Item 26 (`FA001`, `FA002`, Ruff `ASYNC`)
- [ ] `yield` dependency `except` blocks re-raise exceptions — Item 22 (`FA013`)
- [ ] CORS does not combine `allow_credentials=True` with `"*"` — Item 38 (`FA012`)
- [ ] Passwords use `pwdlib` (Argon2); JWT uses `PyJWT` with explicit `algorithms=` — Item 36 (`FA010`, `FA020`)
- [ ] Non-existent users still undergo dummy-hash verification — Item 36
- [ ] No `pydantic.v1` usage — Item 3 (`FA006`)
- [ ] Auth failure returns `401` + `WWW-Authenticate`; insufficient permission returns `403` — Item 37
- [ ] Error responses do not leak exception strings, stack traces, or SQL — Item 43

## Medium
- [ ] No `on_event` or `**extra` parameter kwargs — Item 3 (`FA003`, `FA022`; `**extra` raises `TypeError` in 0.155+)
- [ ] Production table creation/changes use migrations, not `create_all` — Item 35 (`FA015`)
- [ ] Request body size limits are enforced at both proxy and app — Item 40
- [ ] `strict_content_type=False` is not set (or has a documented justification) — Item 40 (`FA014`)
- [ ] Forwarded-header trust is restricted to proxy IPs (`--forwarded-allow-ips`) — Item 39
- [ ] `passlib` is not used for hashing new passwords — Item 36 (`FA011`)
- [ ] Heavy or retry-required work is not placed in `BackgroundTasks` — Item 29
- [ ] CPU-bound work is not executed directly in request handlers — Item 28
- [ ] Shared resources are created and closed in `lifespan` (not connected at import time) — Item 8
- [ ] `AsyncSession` is not shared across concurrent tasks; relationships are eager-loaded — Item 34
- [ ] Dockerfile `CMD` uses exec form; `--workers` is not stacked inside replicated containers — Items 48, 49
- [ ] Tests use `with TestClient` to run `lifespan` and clear `dependency_overrides` — Items 45, 47

## Low
- [ ] Parameters and dependencies use `Annotated` (dependencies as type aliases) — Items 9, 19 (`FA008`, Ruff `FAST002`)
- [ ] No `Ellipsis` (`...`) defaults — Item 10 (`FA007`)
- [ ] Return type or `response_model` is declared without duplication — Item 11 (Ruff `FAST001`)
- [ ] No `ORJSONResponse` / `UJSONResponse` / `response_model_include` / `response_model_exclude` — Items 30, 11 (`FA004`, `FA021`)
- [ ] No `FastAPI(root_path=)` or `Query(regex=)` — Items 50, 3 (`FA005`, `FA023`; deprecated but still works)
- [ ] No `RootModel` — Item 15 (`FA009`)
- [ ] One HTTP method per function — Item 16 (`FA016`)
- [ ] `PATCH` uses `exclude_unset=True` — Item 17
- [ ] `status_code` (`201`/`204`) and key `responses` are declared — Item 18
- [ ] `prefix` and `tags` are defined on `APIRouter` — Item 6
- [ ] Settings are injected via `get_settings` dependency — Item 7
- [ ] Classes are not passed directly to `Depends()` (excluding FastAPI's own classes) — Item 24 (`FA017`)
- [ ] Exception handler is registered on `starlette.exceptions.HTTPException` — Item 42 (`FA018`)
- [ ] `[tool.fastapi] entrypoint` and Ruff `FAST`/`ASYNC` are configured — Items 5, 51

## Report Format
```markdown
## Review Results: <target>
Assumptions: FastAPI <version> (<how verified>) / Pydantic <version> / Python <version>. Defaults assumed: <...>
Checks: check_fastapi.py high=<n> medium=<n> low=<n>, ruff <result>, pytest <result or not run + reason>

**Action First**: 1–3 lines highlighting unfixed Critical issues (or items needing a decision) and immediate user actions (e.g., key rotation).

| Severity | Item | Location | Issue | Fix |
|---|---|---|---|---|
| Critical | 36 | app.py:16 | Hardcoded JWT key | Move to Settings.jwt_secret (SecretStr) and rotate the key |

### Behavior Changes (Client-Visible)
- e.g., Removed `hashed_password` from response; changed missing-auth status from 403 to 401

### Out of Scope / Needs Decision (Not Changed)
- ...

### Not Executed
- e.g., Production DB migration (safety gate), type checker (not installed), Docker build
```
