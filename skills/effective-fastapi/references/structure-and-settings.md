# Chapter 2: Structure, Settings, and Lifespan (Items 4–8)

## Contents
1. Item 4: Pick a structure that fits scale and stay consistent
2. Item 5: Keep `main.py` for wiring only; put entrypoint in `pyproject.toml`
3. Item 6: Put router-wide configuration on `APIRouter`
4. Item 7: Load settings with `pydantic-settings` via an `lru_cache` dependency
5. Item 8: Create and close shared resources in `lifespan`

---

## Item 4: Pick a structure that fits scale and stay consistent

The best layout is one that is consistent and predictable (`zhanymkanov`). Choose based on scope:

| Situation | Structure |
|---|---|
| Small, single-purpose service or microservice | By file type: `app/routers/`, `app/models.py`, `app/dependencies.py` (official Bigger Applications) |
| Multi-domain monolith or growing codebase | By domain: `app/<domain>/{router,schemas,models,service,dependencies,exceptions}.py` (Netflix Dispatch style) |
| Existing project | Follow the existing structure; only propose changes |

A domain-oriented template is provided in `assets/app-skeleton/`. File responsibilities:
- `router.py`: Path operations only—HTTP I/O and dependency wiring.
- `schemas.py`: API input and public response models (Item 12). `models.py`: DB table models.
- `service.py`: DB operations and business rules. HTTP-agnostic (no `Request` or `HTTPException`); raises domain exceptions (Item 42).
- `dependencies.py`: Validation dependencies such as existence and ownership checks (Item 20).

Import across domains with explicit namespaces (`from app.auth import service as auth_service`). Use the `clean-architecture` skill to decide how strictly to separate layers (e.g., ports and adapters).

Sources: https://fastapi.tiangolo.com/tutorial/bigger-applications/, https://github.com/zhanymkanov/fastapi-best-practices#project-structure

## Item 5: Keep `main.py` for wiring only; put entrypoint in `pyproject.toml`

`main.py` should only construct `FastAPI`, register middleware and exception handlers, and call `include_router`—no endpoint implementations. Wrap construction in `create_app(settings: Settings | None = None)` and define `lifespan` inside it so tests can build apps with custom settings (`dependency_overrides` does not apply to `lifespan` or middleware; see `assets/app-skeleton/app/main.py` and Item 47).

When reviewing or refactoring an existing single-file app, do not split it into multiple files unless asked. Tidy `create_app()` and `lifespan` in place, and propose splitting as a recommendation.

```toml
# pyproject.toml — discovered by fastapi dev / fastapi run / VS Code extension / FastAPI Cloud
[tool.fastapi]
entrypoint = "app.main:app"
```
This lets you run `uv run fastapi dev` without passing a path. Passing `fastapi dev app/main.py` manually means other tooling may fail to discover the app.

Sources: https://fastapi.tiangolo.com/tutorial/bigger-applications/, bundled official skill

## Item 6: Put router-wide configuration on `APIRouter`

```python
# Do
router = APIRouter(
    prefix="/items",
    tags=["items"],
    dependencies=[Depends(verify_token)],
    responses={404: {"description": "Not found"}},
)
app.include_router(router)

# Don't (scatters router config at the include site for a router you own)
router = APIRouter()
app.include_router(router, prefix="/items", tags=["items"])
```
- Do not add a trailing `/` to `prefix`.
- Return values from router-level `dependencies` are not passed to path operations (use them for side effects like auth checks).
- Dependency execution order: router -> decorator -> parameter.
- Exception: When mounting a third-party/shared router you cannot modify (e.g., an admin router from a shared package), pass `prefix=...` and `dependencies=...` to `include_router(...)`. You can also include the same router twice (e.g., under `/api/v1` and `/api/latest`).
- Since 0.137, `include_router` is live: routes added to a router after inclusion are still reflected. Do not touch `router.routes`, which is an internal detail.

Sources: bundled official skill `path-operations.md`, https://fastapi.tiangolo.com/tutorial/bigger-applications/

## Item 7: Load settings with `pydantic-settings` via an `lru_cache` dependency

```python
from functools import lru_cache
from typing import Annotated
from fastapi import Depends
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")   # In tests: Settings(_env_file=None, ...)
    app_name: str = "Example API"
    database_url: str
    jwt_secret: SecretStr          # No default—missing secret fails fast at startup
    cors_origins: list[str] = []

@lru_cache
def get_settings() -> Settings:
    return Settings()

SettingsDep = Annotated[Settings, Depends(get_settings)]
```
- Exposing settings via a function rather than a module-level global makes them overridable in tests with `app.dependency_overrides[get_settings]` (Item 25). Without `lru_cache`, `.env` is re-read on every request.
- Wrap secrets in `SecretStr` so they never appear in `repr()` or logs; extract with `.get_secret_value()`. Never put default secret values in code (FA019).
- In larger apps, split `BaseSettings` per domain (e.g., `AuthConfig`).
- Never commit `.env`; provide `.env.example` instead.
- `pydantic-settings` is included in `fastapi[standard]` (0.126+).

Sources: https://fastapi.tiangolo.com/advanced/settings/, https://github.com/zhanymkanov/fastapi-best-practices#decouple-pydantic-basesettings

## Item 8: Create and close shared resources in `lifespan`

Heavy shared resources—DB engines, HTTP clients, ML models—should be created once in `lifespan` (not at import time) and closed on shutdown.

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypedDict
import httpx
from fastapi import FastAPI, Request

class State(TypedDict):
    http: httpx.AsyncClient

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[State]:
    async with httpx.AsyncClient(timeout=10) as http:
        yield {"http": http}          # lifespan state: accessible via request.state.http

app = FastAPI(lifespan=lifespan)

def get_http(request: Request) -> httpx.AsyncClient:
    return request.state.http
```
- In a synchronous app (sync SQLModel `Session` with `def` endpoints), keeping a sync `httpx.Client` in lifespan state is fine: constructing and closing it does minimal I/O, and requests run in the threadpool. Closing a sync client inside an `async` lifespan triggers Ruff `ASYNC212`; suppress that line with `# noqa: ASYNC212` and a reason.
- Prefer lifespan state (the yielded dict) over `app.state`—it can be typed with `TypedDict` and is cleaner to swap in tests (Kludex #6).
- `lifespan` and `on_event` cannot be combined (providing `lifespan` causes `on_event` handlers to be ignored).
- Sub-apps mounted with `app.mount()` do not run their own `lifespan`.
- In tests, `lifespan` only runs when using `with TestClient(app)` (Item 45).
- Threadpool limits are also tuned here (Item 27).
- Do not create production DB tables here (Item 35).

Sources: https://fastapi.tiangolo.com/advanced/events/, https://github.com/Kludex/fastapi-tips#6-use-lifespan-state-instead-of-appstate
