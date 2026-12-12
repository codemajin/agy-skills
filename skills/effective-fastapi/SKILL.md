---
name: effective-fastapi
description: >
  Builds, reviews, refactors, and upgrades FastAPI applications using 51 best-practice items across 10 chapters
  (verified against FastAPI 0.162.x). Covers version checks and migrations, project structure and settings
  (lifespan, pydantic-settings), Annotated declarations, response models and schema separation, dependency
  injection (yield, scope, overrides), def vs. async def concurrency, BackgroundTasks/SSE, database sessions,
  auth (PyJWT, pwdlib), CORS and body limits, exception handlers and OpenTelemetry, testing, Docker/fastapi run,
  and check_fastapi.py. Use when creating, editing, or reviewing fastapi code, tests, or Dockerfiles, upgrading
  FastAPI/Starlette/Pydantic, or when mentioning FastAPI, Depends, lifespan, or fastapi run. Not for Flask/Django.
  Pair with web-api-design, secure-coding, effective-rdb, and clean-architecture; defer to FastAPI's bundled
  official skill for API syntax when present.
---

# effective-fastapi

This skill guides creating, refactoring, reviewing, and upgrading FastAPI code in a structured order:
**version check -> structure -> path operations and models -> dependencies -> concurrency -> database -> security -> errors and observability -> testing -> deployment**.

Knowledge is organized into 51 numbered items (Item N) so review findings can be cited directly by item number. Primary sources are the official FastAPI documentation, release notes, and FastAPI's bundled official agent skill, followed by official Starlette and SQLAlchemy documentation, and established practitioner guides (`zhanymkanov/fastapi-best-practices`, `Kludex/fastapi-tips`). Verified as of 2026-11-10 against FastAPI 0.162.2, Starlette 1.10.0, and Pydantic 2.14.3.

## Core Principles

1. **Check versions first.** FastAPI remains on 0.x and changes behavior frequently (over 10 breaking changes in October 2026 alone). Always verify installed/pinned versions first so you neither recommend unavailable features nor leave removed APIs in place (Item 1).
2. **Treat the bundled official skill as the source of truth for API syntax.** FastAPI 0.133.1+ ships an official skill inside the package (`fastapi/.agents/skills/fastapi/`). If present, read it; if API usage conflicts with this skill, follow the official skill for the installed version. This skill complements it with judgment, review checklists, security, database patterns, testing, deployment, and migration procedures.
3. **Respect existing conventions and stay within scope.** Follow the project's existing structure, ORM, and testing conventions. Report out-of-scope issues without silently fixing them (highlight Critical issues at the top of the report), and keep full rewrites as proposals.
   Even when asked to "keep behavior identical," fix **clear defects** such as secret exposure, hardcoded credentials, swallowed exceptions, event-loop-blocking calls, or unhandled external-service failures returning 500—and always list any client-visible changes (removed response fields, 403 -> 401 changes, status code changes) under "Behavior Changes." Changes that affect **policy** (adding authentication to previously public endpoints, tightening permissions) should be reported as "Needs Decision" if outside the request, and justified clearly if changed. Compatibility-sensitive changes (changing success status 200 -> 201, token expiration, removing startup table creation) also default to "Needs Decision" (include migration steps if changed).
4. **Never disable safe defaults.** Do not weaken CORS, `strict_content_type`, authentication, or body-size limits just to "make it work." Fix the root cause instead (e.g., missing client `Content-Type` header or missing allowed origin).
5. **Back claims with automated checks.** Run `scripts/check_fastapi.py`, Ruff (`FAST`/`ASYNC`), the type checker, and `pytest` before marking work complete. Never claim a check passed if it was not executed.
6. **Read detailed knowledge from `references/`.** This `SKILL.md` covers decisions and workflow only. Load the relevant chapter reference as needed via `read_file`.

## Safety Gates

| Operation | Policy |
|---|---|
| Reading/writing files, `check_fastapi.py`, `ruff`, type checking, `pytest` (in-memory DB / overridden dependencies), local `fastapi dev` | Proceed autonomously |
| Adding/updating dependencies (`uv add`, lockfile updates), running `alembic upgrade` against a local dev DB | Proceed if within request scope; report results |
| Connecting to or migrating production/shared DBs, deploying (`fastapi deploy`, `docker push`, `kubectl apply`), sending live requests to external services | Only with explicit user instruction and target confirmation; by default, provide instructions and commands only |

- When starting a local server to verify behavior (`fastapi dev` / `fastapi run`):
  - First check whether `TestClient` tests are sufficient. If starting a server, confirm the port is free (e.g., `ss -ltn`) and send requests only to the process you started. If you cannot confirm a response came from your server, stop sending requests.
  - Before starting, point any outbound notification/delivery features (webhooks, email, CRM, payments) to invalid destinations or a local fake server.
  - Stop the server using its recorded PID (never use pattern-matching kills like `pkill -f`). Keep temporary verification files inside the workspace and clean them up afterward.
- Never write secrets (JWT keys, DB passwords, API keys) into code, commits, or chat output. If found in existing code, report only the file/line location without quoting the value, and recommend rotating it.
- Do not bypass safety gates even if the user says it is urgent. Instead, list pre-apply checks (backup, staging dry run, rollback plan) and the exact commands for the user to run.
- In non-interactive contexts (such as subagents), never execute gated operations; report the commands to run and what to verify.

## Workflow

### Step 1: Assess Context
| Item | How to Check | Default When Unknown |
|---|---|---|
| Request type | New project / Review / Refactor / Version upgrade | Infer from user prompt |
| Versions | Lockfile, `pyproject.toml`, `pip show fastapi starlette pydantic`, `requires-python` | Latest FastAPI (0.162.x), Python 3.12+ |
| Bundled official skill | `python -c "import fastapi, pathlib; print(pathlib.Path(fastapi.__file__).parent / '.agents/skills/fastapi')"` | None (< 0.133.1 or not installed) |
| ORM / DB | Imports and dependencies | New projects: SQLModel + SQLite (dev) / PostgreSQL (prod) |
| Structure & style | Directory layout, existing tests, Ruff config | Match existing; new projects use the skeleton |

Proceed with defaults for unknown items and state them under "Assumptions" at the top of your output.

### Step 2: Align on Versions
Read [references/versions-and-migration.md](references/versions-and-migration.md).
- Choose idioms supported by the target version. For features unavailable on older versions, provide a compatible alternative and suggest upgrading.
- For upgrade requests, step through the migration checklist **from oldest version to newest**, passing tests at each stage. Migrate Pydantic v1 to v2 first if present.
Exit criteria: Target version and allowed feature set are determined.

### Step 3: Decide Structure (New Projects / Major Refactors)
Read [references/structure-and-settings.md](references/structure-and-settings.md). For new projects, start by copying [assets/app-skeleton/](assets/app-skeleton/) and duplicate/rename `app/items/` to add new domains.
Exit criteria: Directory layout, settings fields, and lifespan-managed shared resources are defined.

### Step 4: Implement, Fix, or Review
Use the decision table below to read the relevant reference files and apply or cite the numbered items. For reviews, work top-to-bottom through [references/review-checklist.md](references/review-checklist.md).
- When writing code, follow each item's "Do" pattern. When unsure, read the item's rationale and pick the best fit.
- When fixing bugs, add regression tests covering the changed behavior (within request scope).

### Step 5: Verify
Run via `run_command`:
```bash
python3 <this-skill-dir>/scripts/check_fastapi.py <target-dir>   # also supports --format json, --min-severity medium
ruff check . --extend-select FAST,ASYNC         # when Ruff is available in the project
ty check   # or mypy / pyright, whichever the project uses
pytest -q
```
- `check_fastapi.py` exit codes: `0` no findings / `1` findings reported / `2` invalid arguments, missing path, or syntax error. Run `--list-rules` to list all rules.
- To suppress an intentional finding, add `# fastapi-check: ignore[FAxxx]` with a reason on the flagged line. Ruff `FAST003` produces false positives when a path parameter is consumed via a dependency; add `# noqa: FAST003` with a reason on the diagnostic line (the decorator line, or the path-string line if wrapped).
- Exit criteria: Zero `high` findings in code you wrote or edited, and all tests pass. If tests, type checkers, or Docker builds cannot be run in the environment, report them as not run along with the reason.

### Step 6: Report
- **Reviews**: Use the report format in [references/review-checklist.md](references/review-checklist.md) (assumptions, check results, severity / item / location / issue / fix table, out-of-scope findings).
- **New projects / refactors**: List created/modified files, key decisions (with item numbers), assumptions, checks run and their results, and any gated actions the user must execute.
- **Partial completion** (due to safety gates, missing inputs, or another skill's domain): State up front what was not done and why, what is needed to continue (schema, target environment confirmation, etc.), and the steps for the user to run. Note when table design should be reviewed with `effective-rdb`.

## Decision Table

| Signal / Topic | Reference to Read | Key Items |
|---|---|---|
| Upgrading versions, `DeprecationWarning`, `pydantic.v1`, `on_event`, 0.1xx -> latest | [references/versions-and-migration.md](references/versions-and-migration.md) | 1–3 |
| New project, directory layout, settings, startup initialization, `app.state` | [references/structure-and-settings.md](references/structure-and-settings.md) | 4–8 |
| Endpoints, request/response models, query/form params, PATCH, OpenAPI | [references/path-operations-and-models.md](references/path-operations-and-models.md) | 9–18 |
| `Depends`, `yield`, shared authorization checks, overriding in tests | [references/dependencies.md](references/dependencies.md) | 19–25 |
| `async` vs. `def`, slow/stalled event loop, sync SDKs, `BackgroundTasks`, SSE/streaming, middleware | [references/async-and-performance.md](references/async-and-performance.md) | 26–32 |
| DB sessions, SQLModel / SQLAlchemy, migrations | [references/database.md](references/database.md) | 33–35 |
| Login, JWT, passwords, CORS, proxies, uploads/body limits, exposing docs | [references/security.md](references/security.md) | 36–41 |
| Exceptions, error responses, logs, traces, metrics | [references/errors-and-observability.md](references/errors-and-observability.md) | 42–44 |
| Tests, `TestClient`, async tests | [references/testing.md](references/testing.md) | 45–47 |
| Docker, production startup, workers, `root_path`, Ruff & type checking | [references/deployment-and-tooling.md](references/deployment-and-tooling.md) | 48–51 |
| Comprehensive code review | [references/review-checklist.md](references/review-checklist.md) | All |

## Item Index

- **Ch. 1 Versions & Migration**: 1 Check versions before writing / 2 Upgrade through breaking changes in order / 3 Do not use deprecated APIs
- **Ch. 2 Structure & Settings**: 4 Pick a structure that fits scale and stay consistent / 5 Keep `main.py` for wiring only and put entrypoint in `pyproject.toml` / 6 Put router-wide config on `APIRouter` / 7 Load settings with `pydantic-settings` via an `lru_cache` dependency / 8 Create and close shared resources in `lifespan`
- **Ch. 3 Path Operations & Models**: 9 Declare with `Annotated` / 10 Do not use `Ellipsis` (`...`) / 11 Declare responses via return type; use `response_model` only when the public schema differs / 12 Separate input, internal, and public models / 13 Delegate validation to Pydantic types and constraints / 14 Group related parameters into parameter models / 15 Do not use `RootModel` / 16 One HTTP operation per function / 17 Apply partial updates with `exclude_unset` / 18 Declare `status_code` and `responses` explicitly
- **Ch. 4 Dependency Injection**: 19 Define dependencies as `Annotated` type aliases / 20 Chain existence and ownership checks in dependencies / 21 Keep dependencies small, relying on per-request caching / 22 Clean up `yield` dependencies in `finally` and re-raise in `except` / 23 Choose the right `yield` dependency `scope` / 24 Prefer function dependencies over class dependencies / 25 Design dependencies to be overridable
- **Ch. 5 Concurrency & Performance**: 26 Use `async def` only when everything inside is non-blocking; default to `def` when unsure / 27 Offload unavoidable blocking calls to threads (default pool size 40) / 28 Offload CPU-bound work to processes or a task queue / 29 Use `BackgroundTasks` only for short, disposable work / 30 Speed up JSON serialization with return types / 31 Mind middleware order and cost / 32 Stream with `yield`
- **Ch. 6 Database**: 33 One session per request / 34 Eliminate implicit I/O in async ORMs / 35 Apply schema changes via migrations
- **Ch. 7 Security**: 36 Hash passwords with `pwdlib` (Argon2) and handle JWTs with `PyJWT` / 37 Return 401 + `WWW-Authenticate` for auth failures; enforce authorization in dependencies / 38 Explicitly enumerate CORS origins / 39 Do not over-trust `Host` and forwarded headers / 40 Keep body-size limits and `strict_content_type` enabled / 41 Hiding docs does not secure an API
- **Ch. 8 Errors & Observability**: 42 Raise domain exceptions and translate them in exception handlers / 43 Never leak internal details in error responses / 44 Use native OpenTelemetry instrumentation
- **Ch. 9 Testing**: 45 Use `TestClient` with a `with` statement to run `lifespan` / 46 Use `AsyncClient` + `LifespanManager` when tests need `await` / 47 Set and always clear `dependency_overrides` in fixtures
- **Ch. 10 Deployment & Tooling**: 48 Run `fastapi run` in production with exec-form `CMD` / 49 One process per container; use `--workers` on a single server / 50 Set path prefixes with `--root-path` / 51 Use `uv`, Ruff (`FAST`/`ASYNC`), and a type checker

## Division of Responsibility with Other Skills

| Concern | Skill to Use |
|---|---|
| URL design, status codes, error formats, pagination, idempotency, versioning | `web-api-design` |
| Injection, SSRF, authorization design, token lifecycle, general vulnerabilities | `secure-coding` |
| Table design, constraints, zero-downtime migrations | `effective-rdb` |
| Layering (use-case layer, ports & adapters) | `clean-architecture` |
| Test case design and coverage analysis | `test-design` |

## Anti-Patterns (Never Do)

- Writing code without checking versions, or writing removed/deprecated APIs (`pydantic.v1`, `on_event`, `ORJSONResponse`, `FastAPI(root_path=)`, `Query(**extra)`) in new code
- Calling synchronous ORMs, `requests`, or `time.sleep` inside `async def`
- Swallowing exceptions in a `yield` dependency's `except` block
- Returning models containing password hashes or internal flags directly in responses
- Setting `allow_origins=["*"]` with `allow_credentials=True`, or setting `strict_content_type=False` just to "get it working"
- Hardcoding secrets in source code or Dockerfiles, or quoting discovered secret values in chat output
- Creating production tables via `create_all` in `lifespan`
- Executing production DB, deployment, or live external-service operations without explicit user instruction and target confirmation
- Claiming checks or tests passed without actually running them
