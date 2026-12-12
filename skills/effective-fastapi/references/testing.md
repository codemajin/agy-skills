# Chapter 9: Testing (Items 45–47)

Deciding which test cases and scenarios to cover belongs to the `test-design` skill. This chapter covers structuring FastAPI tests.

## Item 45: Use `TestClient` with a `with` statement to run `lifespan`

```python
def test_read_items():
    with TestClient(app) as client:          # Runs lifespan startup here
        assert client.get("/items/").status_code == 200
    # Lifespan shutdown runs on exit
```
Instantiating `TestClient(app)` without `with` skips `lifespan`, leaving lifespan state (such as `request.state.engine`) uninitialized. Wrap `TestClient` in `with` inside your pytest fixture (see `assets/app-skeleton/tests/conftest.py`).
- When synchronous `def` tests are sufficient (verifying HTTP inputs/outputs), `TestClient` is the simplest choice.
- On Starlette 1.9+, `client.stream()` can return before the app finishes processing; watch assertion ordering when testing streaming responses.

Source: https://fastapi.tiangolo.com/advanced/testing-events/

## Item 46: Use `AsyncClient` + `LifespanManager` when tests need `await`

When test functions themselves must be `async def` (e.g., querying an async DB directly):
```python
import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

@pytest.fixture
async def client():
    async with LifespanManager(app) as manager:                 # AsyncClient does not trigger lifespan
        async with AsyncClient(
            transport=ASGITransport(app=manager.app),
            base_url="http://test",
        ) as c:
            yield c

@pytest.mark.anyio
async def test_create(client: AsyncClient):
    r = await client.post("/items/", json={"name": "Pen", "price": 1.5})
    assert r.status_code == 201
```
- `pytest.mark.anyio` uses AnyIO's pytest plugin (`anyio` is already a FastAPI dependency). If using async fixtures, define an `anyio_backend` fixture returning `"asyncio"` so `trio` is not required.
- `RuntimeError: Task attached to a different loop` occurs when event-loop-bound objects (engines, clients) are created at module import time. Always create them inside `lifespan` or a fixture.

Sources: https://fastapi.tiangolo.com/advanced/async-tests/, https://github.com/Kludex/fastapi-tips#5-use-httpxs-asyncclient-instead-of-testclient

## Item 47: Set and always clear `dependency_overrides` in fixtures

```python
@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,          # Share one in-memory DB across threads
    )
    SQLModel.metadata.create_all(engine)   # create_all is appropriate for tests
    with Session(engine) as session:
        yield session

@pytest.fixture
def app():
    # lifespan and middleware run outside DI, so dependency_overrides[get_settings] cannot
    # change CORS, engine, or body-limit config. Pass test settings into create_app().
    return create_app(Settings(_env_file=None, database_url="sqlite://", jwt_secret="t" * 32))

@pytest.fixture
def client(app, session):
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()       # Prevent leaking overrides to other tests

@pytest.fixture
def auth_client(client):
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1, email="a@example.com", hashed_password="x"
    )
    return client
```
- If `Settings` has required fields without defaults (such as `jwt_secret`), module-level `app = create_app()` in `app/main.py` requires those env vars at import time. Even with `create_app`, set `os.environ.setdefault(...)` at the top of `conftest.py` before importing `app`. Do not add `# noqa: E402` unless Ruff has `E402` enabled (otherwise Ruff flags `RUF100`).
- In legacy apps that cannot adopt `create_app(settings)`, set `os.environ.setdefault("JWT_SECRET", ...)` before importing `app` and call `get_settings.cache_clear()`.
- Use `Settings(_env_file=None, ...)` so tests never depend on a developer's local `.env`.
- For authenticated endpoints, override `get_current_user` in general tests, or create a test user and obtain a real token via `/auth/token` when testing auth itself.
- Override external API client dependencies (`get_http`) so tests never contact third-party services.
- The skeleton's test suite also verifies that safe defaults remain active: validation error (`422`), unknown query param (`422`), missing JSON `Content-Type` (`422`), and oversized body (`413`).

Sources: https://fastapi.tiangolo.com/advanced/testing-dependencies/, https://fastapi.tiangolo.com/advanced/settings/
