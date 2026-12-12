# Chapter 1: Versions and Migration (Items 1–3)

Latest verified versions as of 2026-11-10: FastAPI 0.162.2 / Starlette 1.10.0 / Pydantic 2.14.3 / Uvicorn 0.54.0 / SQLModel 0.0.48 / SQLAlchemy 2.1.8 / pydantic-settings 2.16.2.

## Contents
1. Item 1: Check versions before writing code
2. Item 2: Upgrade through breaking changes in order (migration checklist)
3. Item 3: Do not use deprecated APIs
4. Feature availability by version (minimum versions)

---

## Item 1: Check versions before writing code

FastAPI stays on 0.x and changes behavior nearly every month (over 10 breaking changes in October 2026 alone). Writing code without checking versions leads to recommending outdated idioms or using features unavailable in the project's installed version.

Check in this order:
```bash
uv pip show fastapi starlette pydantic 2>/dev/null || pip show fastapi starlette pydantic
grep -nE 'fastapi|starlette|pydantic' pyproject.toml uv.lock requirements*.txt poetry.lock 2>/dev/null | head
grep -n 'requires-python' pyproject.toml
# If the bundled official skill (0.133.1+) exists, read it—it is the source of truth for API usage
python -c "import fastapi, pathlib; p = pathlib.Path(fastapi.__file__).parent / '.agents/skills/fastapi/SKILL.md'; print(p if p.exists() else 'none')"
```

- Priority order: lockfile version -> `pyproject.toml` constraints -> installed package -> default (latest). Report any mismatch.
- Python version: FastAPI 0.129+ requires Python 3.10+. Starlette 1.8+ requires Python 3.11+, so **on Python 3.10, even the latest FastAPI resolves to Starlette <= 1.7** (lacking newer features like `max_body_size` / Early Hints). Recommend Python 3.12+ for new projects.
- Unless there is a reason to stay on an older version, write for the latest release and suggest upgrading (Item 2).

## Item 2: Upgrade through breaking changes in order

Jumping straight to the latest version makes it hard to tell which change broke what. Work through the table below from **oldest to newest**, passing tests at each stage. (The table is ordered newest-first.)

| Version | Change | Check / Action |
|---|---|---|
| 0.162.0 | Omitted `bool` form fields use their default or raise a missing error (stopped inferring `False`) | Use `agree: bool = False` for HTML checkboxes |
| 0.160.0 | Parameter model `extra` applies to sibling parameters in the same location | Audit `extra="forbid"` models combined with standalone `Query` params |
| 0.155.0 | Unknown kwargs (`Query(**extra)`, etc.) raise `TypeError` | Move to `json_schema_extra={...}` |
| 0.152.0 | Validation error `loc` for Header models uses the HTTP header name (e.g., `int-val`) | Check clients/tests parsing validation error `loc` |
| 0.151.0 | Distinguishes explicit JSON `null` from omitted fields; non-nullable types reject `null` even with a default | Change type to `X \| None` if clients send `null` |
| 0.148–0.150 | Defaults for omitted values are not treated as input (not validated, excluded by `exclude_unset`); empty strings / unselected files are treated as missing | Add `Field(validate_default=True)` if defaults must be validated |
| 0.146.0 | `FastAPI(root_path=...)` deprecated | Use `fastapi run --root-path /api` (Item 50) |
| 0.145.0 | Removed `openapi_prefix` and `FastAPI(**extra)` | Remove usages |
| 0.143.0 | OpenTelemetry exporter auto-configuration is opt-in | Set `FASTAPI_OTEL_AUTO_CONFIGURE=true` (Item 44) |
| 0.137.0 | Routers are retained live instead of copied; `router.routes` is an internal tree | Replace `router.routes` traversal/mutation with `iter_route_contexts()` (0.137.2) or public APIs |
| 0.136.3 | Rejects headers containing underscores by default | Check clients sending headers like `X_Token` |
| 0.132.0 | JSON bodies require a JSON `Content-Type` (`strict_content_type`) | Only set `FastAPI(strict_content_type=False)` for legacy clients that cannot send it (Item 40) |
| 0.131.0 | `ORJSONResponse` / `UJSONResponse` deprecated | Use return types instead (Item 30) |
| 0.129.0 | Dropped Python 3.9 (0.125 dropped 3.8) | Upgrade Python |
| 0.128.0 | Removed `pydantic.v1` (0.126 dropped Pydantic v1 itself; minimum pydantic 2.7) | Complete Pydantic v2 migration first (below) |
| 0.122.0 | Security classes return **401** (previously 403) when credentials are missing | Update tests/clients expecting 403; if legacy behavior is required, subclass and override (official how-to: `authentication-error-status-code`) |
| 0.121.0 | Added `scope` for `yield` dependencies | Use `scope="function"` for dependencies that must close before response streaming (Item 23) |
| 0.118.0 | `yield` dependency teardown runs after response is sent (stays alive during `StreamingResponse`) | Audit code assuming teardown happens before response is sent |
| 0.115.0 | Query/Header/Cookie parameter models | — |
| 0.100.0 | Pydantic v2 support | — |

### Recommended Upgrade Stages
You do not need to bump one minor version at a time. Group upgrades around major breaking-change boundaries and run tests with deprecation warnings turned into errors at each stage:
```bash
# FastAPIDeprecationWarning (0.127.1+) subclasses UserWarning, so error::DeprecationWarning alone misses it
pytest -q -W error::DeprecationWarning -W "error::fastapi.exceptions.FastAPIDeprecationWarning"   # 0.127.1+
pytest -q -W error::DeprecationWarning                                                           # <= 0.127.0
```
If third-party libraries emit unrelated warnings, selectively ignore them with `-W "ignore::DeprecationWarning:<module_name>"`.

| Stage | Target Version | Fixes Required in This Stage |
|---|---|---|
| 0 | Current | Ensure test coverage; migrate `on_event` -> `lifespan` (`lifespan` works since 0.93+) |
| 1 | 0.118 | `yield` dependency teardown timing; still works with Pydantic 1.x (Pydantic 1.x support ends in 0.126) |
| 2 | 0.127 | Pydantic v2 migration (below), 0.122 401 status change, Python 3.10+ |
| 3 | 0.137 | Finish removing `pydantic.v1` (0.128), `ORJSONResponse` (0.131), `strict_content_type` (0.132), `router.routes` (0.137); Python 3.11+ recommended |
| 4 | Latest | `root_path` (0.146), OTel (0.143), form/null/default handling (0.147–0.162), `**extra` (0.155) |

### Pydantic v1 -> v2 (Apps on < 0.100 or Using `pydantic.v1`)
First check the installed Pydantic version: `python -c "import pydantic; print(pydantic.VERSION)"`. FastAPI < 0.119 cannot handle `pydantic.v1` models running on Pydantic 2.x (per the 0.119 release notes), so **if an app on FastAPI < 0.119 is running `from pydantic.v1 import BaseModel`, it is almost certainly using Pydantic 1.10.17+ (1.x)**.
- **If Pydantic 1.x is installed** (`pydantic.v1` is the 1.10.17+ compatibility namespace): upgrade to FastAPI 0.119–0.127 and Pydantic 2.x together. `from pydantic.v1 import ...` keeps working via Pydantic 2.x's bundled compatibility layer, allowing incremental migration below.
- **If Pydantic 2.x is already installed**: proceed directly to the steps below.

1. On FastAPI 0.119–0.127, `pydantic.v1` and v2 models can coexist in the same app, so migrate model by model. FastAPI 0.126 drops Pydantic 1.x itself, while `pydantic.v1` inside Pydantic 2.x remains supported (with warnings) through 0.127. Remove all `pydantic.v1` usages before 0.128.
2. Key replacements: `class Config:` -> `model_config = ConfigDict(...)`, `orm_mode=True` -> `from_attributes=True`, `.dict()` -> `.model_dump()`, `.json()` -> `.model_dump_json()`, `parse_obj` -> `model_validate`, `@validator` -> `@field_validator`, `@root_validator` -> `@model_validator`, `regex=` -> `pattern=`, and move `BaseSettings` to the `pydantic-settings` package.
3. Official guide: https://fastapi.tiangolo.com/how-to/migrate-from-pydantic-v1-to-pydantic-v2/

### Starlette 1.0 Removals (Large FastAPI Upgrades Move Starlette 0.3x -> 1.x)
Starlette 1.0 (2026-03) removed previously deprecated APIs. Impact is small if you only use FastAPI APIs, but audit direct Starlette usage:
- `Starlette` / `Router` `on_startup` / `on_shutdown` / `on_event()` / `add_event_handler()` -> `lifespan` (FastAPI's own `on_event` was reimplemented internally in 0.128.3 and still runs, though deprecated)
- Starlette's `@app.route()` / `@app.websocket_route()` / `@app.exception_handler()` / `@app.middleware()` decorators (FastAPI's methods of the same names are separate and still work)
- `Jinja2Templates(**env_options)` -> `env=`; `TemplateResponse(name, context)` -> `TemplateResponse(request, name, ...)`; `Jinja2Templates` now enables autoescape by default
- Removed `FileResponse(method=...)`
- Starlette 1.7 requires AnyIO 4; 1.8 requires Python 3.11+
Source: https://github.com/encode/starlette/blob/master/docs/release-notes.md (1.0.0rc1)

### Reading the Target Version's Official Skill
Versions before 0.133.1 do not bundle the official skill. Read the target version's skill after installing it, or from its GitHub tag (`https://github.com/fastapi/fastapi/tree/<version>/fastapi/.agents/skills/fastapi`).

### Migration Execution Notes
- At each stage, run `pytest` with the deprecation warning filters above to surface all deprecated usage.
- List any client-visible behavior changes caused by FastAPI itself (0.122 401 status, 0.132 `strict_content_type`, 0.151 `null` handling, etc.) under "Behavior Changes" (Core Principle 3) and include client verification in the migration plan.
- `scripts/check_fastapi.py` catches deprecated/removed APIs via FA003/FA004/FA005/FA006/FA022/FA023.
- Production dependency updates and deployments are safety-gated: provide steps and verification points, and let the user run them. If DB migrations are involved, follow `effective-rdb` pre-apply checks (SQL inspection, lock timeouts, expand/contract).
- When producing a migration guide without local code, run `check_fastapi.py` on any example code you write and clearly state which checks (such as `pytest`) were not run.

Sources: https://fastapi.tiangolo.com/release-notes/, https://github.com/encode/starlette/blob/master/docs/release-notes.md

## Item 3: Do not use deprecated APIs

| Avoid | Replacement | Check |
|---|---|---|
| `@app.on_event("startup"/"shutdown")` | `lifespan` (Item 8); `on_event` is ignored if `lifespan` is set | FA003 |
| `ORJSONResponse` / `UJSONResponse` | Return type or `response_model` | FA004 |
| `FastAPI(root_path=...)` | `fastapi run --root-path` | FA005 |
| `pydantic.v1` | Pydantic v2 | FA006 |
| `Query(custom="x")` and other `**extra` kwargs | `json_schema_extra={"custom": "x"}` | FA022 |
| `Query(regex=...)` | `pattern=` | FA023 |
| Traversing/mutating `router.routes` directly | Decorators, `include_router()`, `iter_route_contexts()` | — |
| `fastapi-slim` | `fastapi` or `fastapi[standard]` | — |
| `tiangolo/uvicorn-gunicorn-fastapi` Docker image | Official Python image + `fastapi run` (Item 48) | — |
| `@app.vibe()` | April Fools feature in 0.135.3, removed in 0.135.4 | — |

## Feature Availability by Version (Minimum Versions)

| Feature | Minimum Version |
|---|---|
| Query/Header/Cookie parameter models, `extra="forbid"` | 0.115 |
| `yield` dependency `scope` | 0.121 |
| PEP 695 `type` aliases | 0.128.2 |
| Direct Pydantic (Rust) JSON serialization via return type | 0.130 |
| `strict_content_type` | 0.132 |
| Bundled official skill | 0.133.1 |
| JSON Lines / bytes streaming with `yield` | 0.134 |
| SSE (`fastapi.sse.EventSourceResponse`) | 0.135 |
| `app.frontend()` / `router.frontend()` | 0.138 (dependencies in 0.139, `check_dir="auto"` in 0.141) |
| Native OpenTelemetry | 0.142 |
| Security dependencies in WebSockets | 0.144 |
| Multiple & optional parameter models, form model unions | 0.157–0.161 |
| Starlette `RequestBodyLimitMiddleware` / `max_body_size` | Starlette 1.6 (Python 3.11+ environments) |
