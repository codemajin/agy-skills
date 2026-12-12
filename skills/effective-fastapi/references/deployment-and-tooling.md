# Chapter 10: Deployment and Tooling (Items 48–51)

Executing deployments (`docker push`, `kubectl apply`, `fastapi deploy`, etc.) is safety-gated. The agent prepares files and instructions and leaves execution to the user.

## Item 48: Run `fastapi run` in production with exec-form `CMD`

```dockerfile
FROM python:3.14
WORKDIR /code
COPY ./requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt
COPY ./app /code/app
RUN useradd --create-home --uid 10001 app
USER app
CMD ["fastapi", "run", "app/main.py", "--port", "8000"]
```
(The official docs example uses port 80 as root; the example above runs as a non-root user on port 8000.)
- Use `fastapi dev` for local development (auto-reload, `127.0.0.1`) and `fastapi run` for production (`0.0.0.0`, no reload).
- Always use **exec form** (JSON array) for `CMD`. Shell form (`CMD fastapi run ...`) prevents signals from reaching the app, breaking graceful `lifespan` shutdown.
- Base images on the official Python image. `tiangolo/uvicorn-gunicorn-fastapi` is deprecated, and Gunicorn is no longer needed.
- Copy dependency files first to maximize Docker layer caching. With `uv`, export via `uv export --format requirements-txt --no-dev --no-emit-project --output-file requirements.txt` or follow the uv Docker guide (https://docs.astral.sh/uv/guides/integration/docker/).
- `fastapi[standard]` includes `fastapi-cloud-cli`; use `fastapi[standard-no-fastapi-cloud-cli]` if you do not need it.
- Never run migrations inside the app's `CMD`; run them in a pre-deploy job (Item 35).
- Run unprivileged services as a non-root `USER` (Docker official best practice). Non-root users cannot bind ports < 1024, so use port 8000 (or similar). Exclude `.env`, `.venv`, and DB files from the build context with `.dockerignore` (https://docs.docker.com/build/building/best-practices/).
- If `pyproject.toml` is not copied into the image, `[tool.fastapi] entrypoint` is unavailable, so pass the path (`app/main.py`) in `CMD`.
- In environments where `uv.lock` cannot be generated, pin dependencies with `uv pip compile pyproject.toml -o requirements.txt`. Both query the package index (treat as dependency updates; allowed within request scope). If no index is reachable, pin direct dependencies manually, note that transitive dependencies are unpinned, and ask the user to run `uv lock && uv export ...`.
- Match the base image's Python version to the tested version and `requires-python`.
- If running SQLite in a container, mount the DB file on a volume and run table creation/migrations as a separate command. SQLite cannot be shared across multiple replicas—use PostgreSQL or another client-server DB in production.
- Template: `assets/app-skeleton/Dockerfile` and `.dockerignore`.

Source: https://fastapi.tiangolo.com/deployment/docker/

## Item 49: One process per container; use `--workers` on a single server

| Environment | Process Count |
|---|---|
| Kubernetes, ECS, Cloud Run, or other replica-managed platforms | One Uvicorn process per container. Omit `--workers` and scale with replicas |
| Single VM or standalone Docker Compose | `fastapi run --workers 4` (roughly CPU core count). Each worker is a separate process, multiplying memory usage |

- Memory (module globals, `lru_cache`) is not shared across workers. Keep shared state in a DB, Redis, etc.
- `uvloop` and `httptools` are bundled with `uvicorn[standard]` (included in `fastapi[standard]`) and enabled automatically (`uvloop` is not installed on Windows).

Sources: https://fastapi.tiangolo.com/deployment/server-workers/, https://github.com/Kludex/fastapi-tips#1-install-uvloop-and-httptools

## Item 50: Set path prefixes with `--root-path`

When a reverse proxy strips a prefix like `/api` before forwarding, pass `--root-path` at server startup:
```bash
fastapi run --root-path /api --forwarded-allow-ips="10.0.0.5"
```
- `FastAPI(root_path=...)` was deprecated in 0.146 (`FA005`).
- Verify that `/api/docs` resolves `/api/openapi.json` properly. If you do not want `root_path` added to OpenAPI `servers`, pass `FastAPI(root_path_in_servers=False)`.
- See Item 39 for forwarded-header trust boundaries.

Source: https://fastapi.tiangolo.com/advanced/behind-a-proxy/

## Item 51: Use `uv`, Ruff (`FAST`/`ASYNC`), and a type checker

```toml
[tool.ruff]
line-length = 100

[tool.ruff.lint]
extend-select = ["FAST", "ASYNC", "B", "UP", "I"]
```
| Rule | Description |
|---|---|
| `FAST001` | Redundant `response_model` matching the return type |
| `FAST002` | Dependency without `Annotated` |
| `FAST003` | Path parameter missing from function signature. False positive when consumed via a dependency (e.g., `ItemDep`); add `# noqa: FAST003` with a reason on the diagnostic line (the decorator line if single-line, or the path-string line if wrapped by `ruff format`—putting it on the `def` line triggers `RUF100`) |
| `ASYNC210` / `ASYNC251`, etc. | Blocking HTTP calls, `time.sleep`, etc. inside `async` functions |

- Manage dependencies with `uv` (`uv add`, commit `uv.lock`).
- Run a type checker: `ty` (recommended by the official skill), `mypy`, or `pyright`—whichever the project already uses.
- Run this skill's `scripts/check_fastapi.py` alongside Ruff in CI to catch version-migration, security, and dependency issues Ruff does not cover.

Sources: bundled official skill `other-tools.md`, https://docs.astral.sh/ruff/rules/#fastapi-fast
