# Chapter 6: Database (Items 33–35)

Table design, constraints, and zero-downtime migrations belong to the `effective-rdb` skill. This chapter focuses on integrating databases with FastAPI.

## Contents
1. Choosing an ORM
2. Item 33: One session per request
3. Item 34: Eliminate implicit I/O in async ORMs
4. Item 35: Apply schema changes via migrations

---

## Choosing an ORM

| Situation | Choice |
|---|---|
| Existing project | Match the existing ORM |
| New project, CRUD-focused, want to share models with Pydantic | SQLModel (recommended by official skill; built on SQLAlchemy) |
| Complex queries, existing SQLAlchemy codebase, async driver (`asyncpg`) required | SQLAlchemy 2.x (async) |

With either choice, perform joins and aggregations in SQL rather than reassembling rows in Python ("SQL-first, Pydantic-second" per `zhanymkanov`).

## Item 33: One session per request

Create one `Engine` per app (in `lifespan`), and create one session per request via a `yield` dependency.

### SQLModel (Synchronous)
```python
def create_db_engine(url: str) -> Engine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.state.engine) as session:  # engine from lifespan state
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/", response_model=ItemPublic, status_code=201)
def create_item(data: ItemCreate, session: SessionDep) -> Any:  # Sync Session -> def (Item 26)
    item = Item.model_validate(data)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item
```
- SQLite needs `check_same_thread=False` because a single request can span multiple threads (dependency + endpoint).
- SQLite **disables foreign key constraints by default** (allowing orphaned rows). Enable them per connection:
  ```python
  from sqlalchemy import event


  @event.listens_for(engine, "connect")
  def _enable_fk(dbapi_conn, _):
      dbapi_conn.execute("PRAGMA foreign_keys=ON")
  ```
- SQLite returns naive datetimes even for `DateTime(timezone=True)` columns. Store UTC and either attach `tzinfo=UTC` when reading (e.g., in a public model validator) or run tests against PostgreSQL matching production. (Verified on SQLModel 0.0.48 / SQLite.)
- Complete example: `assets/app-skeleton/app/db.py`.

### SQLAlchemy 2.x (Asynchronous)
SQLAlchemy 2.1 does not install `greenlet` automatically, so declare `sqlalchemy[asyncio]` and an async driver (`asyncpg`, `aiosqlite`, etc.) in dependencies (otherwise importing `sqlalchemy.ext.asyncio` raises `ImportError`).
```python
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[State]:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield {"sessionmaker": sessionmaker}
    finally:
        await engine.dispose()  # Explicitly dispose to prevent "Event loop is closed" warnings


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.state.sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/{post_id}")
async def read_post(post_id: int, session: SessionDep) -> PostPublic:
    post = await session.get(Post, post_id)
    ...
```
- Assign commit responsibility consistently to either the service layer or dependency teardown—never commit in both places.
- To release the session before sending the response, use `Depends(get_session, scope="function")` (Item 23).

Sources: https://fastapi.tiangolo.com/tutorial/sql-databases/, https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html

## Item 34: Eliminate implicit I/O in async ORMs

In `AsyncSession`, lazy loading (attribute access triggering implicit SQL) is not supported and raises an error.
- Set `async_sessionmaker(..., expire_on_commit=False)` so reading attributes after commit does not trigger a reload.
- Eager-load relationships: `select(Post).options(selectinload(Post.comments))`.
- Set `lazy="raise"` on relationships so accidental lazy loads fail immediately with `InvalidRequestError`.
- If you must load a relationship later, use `AsyncAttrs` with `await post.awaitable_attrs.comments`.
- **Never share a single `AsyncSession` across concurrent tasks (`asyncio.gather`).** Create a separate session per concurrent task.
- Never call sync `Session` methods (`session.exec()`, etc.) inside `async def` (`FA002`).

Source: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html

## Item 35: Apply schema changes via migrations

- `SQLModel.metadata.create_all()` / `Base.metadata.create_all()` are for local dev and tests only. Never create production tables in `lifespan` or `startup` (`FA015`)—it cannot alter existing tables and leaves no migration history.
- In production, use Alembic (SQLModel also uses Alembic directly) and run migrations as a pre-deploy job separate from the app startup command.
- Keep migrations static, reversible, and descriptively named (`file_template = %%(year)d-%%(month).2d-%%(day).2d_%%(slug)s`).
- Fix constraint names with `MetaData(naming_convention=...)` so autogenerated diffs stay deterministic.
- For quick local setup, provide a standalone script outside app startup, like `python -m app.db` in the skeleton.
- When removing startup `create_all` from an existing app, provide a replacement workflow at the same time so fresh environments still get tables: create an initial revision matching the existing schema, run `alembic stamp head` on existing DBs (records revision without altering tables), and `alembic upgrade head` on fresh DBs. Report this under "Behavior Changes."
- Running `alembic upgrade` against production or shared DBs is safety-gated. Consult `effective-rdb` for pre-apply verification (`alembic upgrade head --sql`, `lock_timeout`, zero-downtime expand/contract).

Sources: https://fastapi.tiangolo.com/tutorial/sql-databases/, https://github.com/zhanymkanov/fastapi-best-practices#migrations-alembic
