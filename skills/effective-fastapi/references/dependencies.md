# Chapter 4: Dependency Injection (Items 19–25)

## Contents
1. Item 19: Define dependencies as `Annotated` type aliases for reuse
2. Item 20: Chain existence and ownership checks in dependencies
3. Item 21: Keep dependencies small, relying on per-request caching
4. Item 22: Clean up `yield` dependencies in `finally` and re-raise in `except`
5. Item 23: Choose the right `yield` dependency `scope`
6. Item 24: Prefer function dependencies over class dependencies
7. Item 25: Design dependencies to be overridable

When to use dependencies: validation that Pydantic cannot express, external resources (DB/HTTP), teardown/cleanup, logic shared across endpoints (auth, early errors), or request data (headers, etc.).

---

## Item 19: Define dependencies as `Annotated` type aliases for reuse

```python
SessionDep = Annotated[Session, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]

@router.get("/me")
def read_me(user: CurrentUser) -> UserPublic: ...
```
This keeps endpoint signatures concise and centralizes override targets. Avoid `user: User = Depends(get_current_user)` (Ruff `FAST002` / `FA008`).
Source: bundled official skill

## Item 20: Chain existence and ownership checks in dependencies

```python
def valid_post_id(post_id: Annotated[int, Path(ge=1)], session: SessionDep) -> Post:
    post = session.get(Post, post_id)
    if post is None:
        raise PostNotFound()             # Domain exception -> 404 via handler (Item 42)
    return post

def owned_post(post: Annotated[Post, Depends(valid_post_id)], user: CurrentUser) -> Post:
    if post.owner_id != user.id:
        raise PostNotFound()             # Do not reveal existence of another user's resource
    return post

OwnedPost = Annotated[Post, Depends(owned_post)]

@router.patch("/{post_id}")
def update_post(post: OwnedPost, data: PostUpdate, session: SessionDep) -> PostPublic: ...
```
- Eliminates repeated checks across endpoints, simplifies unit testing per dependency, and centralizes IDOR (broken object-level authorization) prevention.
- Keep path parameter names consistent (e.g., `/creators/{profile_id}`) so dependencies can be shared.
- When a path parameter is consumed only by a dependency, Ruff `FAST003` reports a false positive; add `# noqa: FAST003` with a reason on the decorator line (see skeleton).

Source: https://github.com/zhanymkanov/fastapi-best-practices#beyond-dependency-injection

## Item 21: Keep dependencies small, relying on per-request caching

Within a single request, FastAPI executes each dependency once and caches its result (e.g., if three dependencies depend on `parse_jwt`, it still runs once). Splitting into small composable dependencies has no extra cost. Only pass `Depends(fn, use_cache=False)` when you explicitly need fresh execution each time.
Source: https://github.com/zhanymkanov/fastapi-best-practices#decouple--reuse-dependencies-dependency-calls-are-cached

## Item 22: Clean up `yield` dependencies in `finally` and re-raise in `except`

```python
# Do
def get_session(request: Request) -> Iterator[Session]:
    with Session(request.state.engine) as session:
        yield session

def get_resource() -> Iterator[Resource]:
    res = open_resource()
    try:
        yield res
    except InternalError:
        logger.exception("resource failed")
        raise                      # Without re-raising, client gets 500 with nothing logged
    finally:
        res.close()

# Don't
def get_db():
    db = Session(engine)
    try:
        yield db
    except Exception:
        print("db error")          # Swallowed exception (FA013)
    finally:
        db.close()
```
- Exceptions raised in path operations (including `HTTPException`) propagate into the `yield` dependency's `except` block. Translating and raising a different `HTTPException` is allowed.
- Do not decorate `yield` dependencies with `@contextmanager` (FastAPI wraps them internally).
- Teardown runs after middleware; `BackgroundTasks` run after all middleware.

Source: https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/

## Item 23: Choose the right `yield` dependency `scope`

| `scope` | Teardown Timing | When to Use |
|---|---|---|
| `"request"` (default) | After the response is sent | Keeping a DB session open during `StreamingResponse` / SSE (0.118+) |
| `"function"` (0.121+) | After the path operation returns, before sending the response | Returning pooled connections early or releasing locks before streaming |

```python
ShortSession = Annotated[Session, Depends(get_session, scope="function")]
```
A `scope="request"` dependency can only depend on `"request"` sub-dependencies; `"function"` can depend on either.
Source: bundled official skill `dependencies.md`

## Item 24: Prefer function dependencies over class dependencies

```python
# Do
@dataclass
class Paginator:
    offset: int = 0
    limit: int = 100

def get_paginator(offset: int = 0, limit: int = 100) -> Paginator:
    return Paginator(offset=offset, limit=limit)

PaginatorDep = Annotated[Paginator, Depends(get_paginator)]

# Don't
async def read(p: Annotated[Paginator, Depends()]): ...      # Exposes __init__ as API parameters (FA017)
```
FastAPI's own classes (such as `OAuth2PasswordRequestForm`) used with `Depends()` are the official idiom and are exempt.
Source: bundled official skill `dependencies.md`

## Item 25: Design dependencies to be overridable

- Access settings (`get_settings`), DB sessions (`get_session`), current user (`get_current_user`), and external API clients (`get_http`) through dependency functions instead of module globals. Tests can then swap them via `app.dependency_overrides[get_session] = ...` (Item 47).
- `dependency_overrides` applies whether the dependency is declared on the path operation, decorator, router, or `include_router`.
- Isolate reads from `Request` (such as lifespan state) into a single small dependency function.

Source: https://fastapi.tiangolo.com/advanced/testing-dependencies/
