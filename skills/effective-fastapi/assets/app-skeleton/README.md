# app-skeleton

Starter template for new FastAPI projects from the `effective-fastapi` skill. Includes a domain-based layout (`app/<domain>/`), `lifespan`, `pydantic-settings`, SQLModel session dependency, exception handlers, request body size limits, and `TestClient` + `dependency_overrides` tests.

## Usage
```bash
cp -r <effective-fastapi-skill-dir>/assets/app-skeleton my-api && cd my-api
uv sync
cp .env.example .env
uv run python -m app.db        # Create tables for local dev (use migrations like Alembic in production)
uv run fastapi dev
uv run pytest
uv run ruff check .
```

## Docker
```bash
uv export --format requirements-txt --no-dev --no-emit-project --output-file requirements.txt
docker build -t my-api . && docker run --rm -p 8000:8000 --env-file .env my-api
```
- In environments where `uv.lock` cannot be generated, pin versions with `uv pip compile pyproject.toml -o requirements.txt`.
- If running SQLite in a container, place the DB file on a volume (`DATABASE_URL=sqlite:////data/app.db`, `-v app-data:/data`) and run table creation (`python -m app.db` or migrations) as a separate command. SQLite cannot be shared across multiple replicas.

## Structure
```text
app/
├── main.py         # create_app(): wiring only (middleware, exception handlers, routers)
├── config.py       # Settings (pydantic-settings) and get_settings / SettingsDep
├── db.py           # Engine factory, get_session / SessionDep
├── exceptions.py   # Base domain exception and handler registration
└── items/          # One package per domain
    ├── models.py       # Table models (DB)
    ├── schemas.py      # Input / public / update models (API)
    ├── service.py      # DB operations and business rules (HTTP-agnostic)
    ├── dependencies.py # Validation dependencies (e.g., existence checks)
    └── router.py       # APIRouter (prefix and tags defined here)
tests/
├── conftest.py     # create_app with test Settings, in-memory SQLite, get_session override
└── test_items.py
pyproject.toml      # [tool.fastapi] entrypoint, Ruff (FAST/ASYNC)
Dockerfile          # Official Python image, non-root user, exec-form fastapi run
.dockerignore / .gitignore / .env.example
```
`requirements.txt` is omitted (generate it from `uv.lock` as shown in the Docker section). Match the Dockerfile's Python version to your tested version and `requires-python`.
To add a new domain, copy and rename `app/items/` and include its router in `app/main.py`.
