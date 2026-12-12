# Chapter 5: Concurrency and Performance (Items 26–32)

## Contents
1. Item 26: Use `async def` only when everything inside is non-blocking; default to `def` when unsure
2. Item 27: Offload unavoidable blocking calls in `async` code to threads
3. Item 28: Offload CPU-bound work to processes or a task queue
4. Item 29: Use `BackgroundTasks` only for short, disposable work
5. Item 30: Speed up JSON serialization with return types
6. Item 31: Mind middleware order and cost
7. Item 32: Stream with `yield`

---

## Item 26: Use `async def` only when everything inside is non-blocking; default to `def` when unsure

| Function Body | Definition | Rationale |
|---|---|---|
| Only awaitable libraries (`httpx.AsyncClient`, `asyncpg`, `AsyncSession`) | `async def` | Runs concurrently on the event loop |
| Contains blocking calls (`requests`, `time.sleep`, sync ORM `Session`, sync SDKs, `boto3`) | `def` | FastAPI runs it in the threadpool so the event loop is not blocked |
| Pure fast computation with no I/O (data mapping, token decoding) | Either; `async def` for dependencies avoids threadpool hop overhead | — |
| Unsure | `def` | Lower blast radius if something blocks |

```python
# Don't: blocks all requests on this worker for the entire duration
@app.get("/ping")
async def ping():
    time.sleep(1)
    requests.post(URL, json=data)

# Do
@app.get("/ping")
def ping():                        # Sync libraries -> def
    time.sleep(1)

@app.get("/ping2")
async def ping2(http: HttpDep):    # Async libraries -> async def
    await asyncio.sleep(1)
    await http.post(URL, json=data)
```
- The same rule applies to dependencies: a dependency yielding a sync `Session` must be `def`.
- Detection: `check_fastapi.py` (`FA001` blocking calls, `FA002` unawaited DB calls), Ruff `ASYNC` rules (`ASYNC210` HTTP, `ASYNC251` sleep, etc.), and at runtime `PYTHONASYNCIODEBUG=1` warns on tasks blocking > 100ms.
- Note on sources: The official skill recommends defaulting to `def` when unsure, whereas Kludex and zhanymkanov lean toward `async def` to avoid thread overhead. This skill defaults to the official recommendation because the failure mode is much safer.

Sources: bundled official skill, https://github.com/Kludex/fastapi-tips#2-be-careful-with-non-async-functions, https://github.com/zhanymkanov/fastapi-best-practices#async-routes

## Item 27: Offload unavoidable blocking calls in `async` code to threads

When an async endpoint must make one synchronous SDK call:
```python
from fastapi.concurrency import run_in_threadpool

@app.post("/upload")
async def upload(file: UploadFile, s3: S3Dep):
    data = await file.read()
    await run_in_threadpool(s3.put_object, Bucket="b", Key=file.filename, Body=data)
```
- Asyncer's `asyncify(fn)(...)` (recommended by the official skill) achieves the same thing. Use `run_in_threadpool` if you prefer not to add a dependency.
- The default threadpool limit is **40** (AnyIO's default limiter). Sync `def` endpoints and dependencies share this pool, so slow sync calls can exhaust it and stall the app. Increase it in `lifespan` if needed:
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    anyio.to_thread.current_default_thread_limiter().total_tokens = 100
    yield
```

Sources: https://github.com/Kludex/fastapi-tips#2-be-careful-with-non-async-functions, bundled official skill `other-tools.md`

## Item 28: Offload CPU-bound work to processes or a task queue

CPU-intensive work such as image processing, large aggregations, or ML inference does not benefit from `await` and cannot run in parallel across threads due to the GIL. Offload it to `ProcessPoolExecutor` (`loop.run_in_executor`) or a task queue (Celery / Arq / RQ), and split the API into acceptance (`202`) and result retrieval. See the `web-api-design` skill for long-running job API design.
Source: https://github.com/zhanymkanov/fastapi-best-practices#cpu-intensive-tasks

## Item 29: Use `BackgroundTasks` only for short, disposable work

`BackgroundTasks` runs **in the same process** after the response is sent. If the worker crashes or restarts, pending tasks are lost—there are no retries or visibility.

| `BackgroundTasks` | Task Queue (Celery / Arq / RQ) |
|---|---|
| A few hundred ms; acceptable if lost (notification emails, audit log appends) | Seconds or longer; needs retries/dead-lettering, uses CPU, or requires scheduling/rate limiting |

```python
@router.post("/signup", status_code=201)
async def signup(data: SignupIn, tasks: BackgroundTasks) -> UserPublic:
    user = await service.create_user(data)
    tasks.add_task(send_welcome_email, user.email)
    return user
```
Dependencies can also accept `BackgroundTasks` and share the same instance. Rule of thumb: if losing the task would page someone, do not put it in `BackgroundTasks`.
Sources: https://fastapi.tiangolo.com/tutorial/background-tasks/, https://github.com/zhanymkanov/fastapi-best-practices#backgroundtasks-vs-a-real-task-queue

## Item 30: Speed up JSON serialization with return types

Since 0.130, when a return type or `response_model` is declared and `response_class` is not overridden, Pydantic serializes directly to JSON bytes in Rust (>2x faster). `ORJSONResponse` and `UJSONResponse` were deprecated in 0.131 (`FA004`).
- Explicitly setting `response_class=JSONResponse` falls back to the slower `jsonable_encoder` + stdlib `json` path.
- Older articles complaining that response models are constructed twice apply only to versions prior to 0.130.
- Write a custom `Response` subclass using `orjson` only if you genuinely need custom `orjson` formatting options (such as indentation).

Sources: https://fastapi.tiangolo.com/advanced/custom-response/#json-performance, release notes 0.130/0.131

## Item 31: Mind middleware order and cost

- **Middleware added later wraps outermost**: it runs first on requests and last on responses. Add `CORSMiddleware` last so it is outermost and attaches CORS headers even to error responses.
- `@app.middleware("http")` is syntactic sugar over `BaseHTTPMiddleware`. For hot paths (middleware touching every request), write a pure ASGI middleware (Kludex #8).
- Tune `GZipMiddleware(minimum_size=1000, compresslevel=5)` rather than relying on defaults (500 bytes, level 9). Starlette 1.4+ offloads large compressions to a thread.
- Use native OpenTelemetry for tracing and metrics rather than custom middleware (Item 44).

Sources: https://fastapi.tiangolo.com/tutorial/middleware/, https://fastapi.tiangolo.com/advanced/middleware/, https://github.com/Kludex/fastapi-tips#8-implement-a-pure-asgi-middleware-instead-of-basehttpmiddleware

## Item 32: Stream with `yield`

```python
from collections.abc import AsyncIterable
from fastapi.sse import EventSourceResponse, ServerSentEvent

@app.get("/items/stream")                                  # JSON Lines (0.134+)
async def stream_items() -> AsyncIterable[Item]:
    async for item in fetch_items():
        yield item

@app.get("/events", response_class=EventSourceResponse)    # SSE (0.135+)
async def events() -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data={"status": "started"}, event="status", id="1")

class PNGStream(StreamingResponse):                        # Bytes
    media_type = "image/png"

@app.get("/image", response_class=PNGStream)
def image():
    with open_image() as f:
        yield from f
```
- Declaring a return type enables Pydantic serialization for each yielded item.
- Prefer `response_class` + `yield` over manually returning `StreamingResponse(...)`.
- `yield` dependencies (such as DB sessions) stay alive during streaming (`scope="request"`, Item 23).
- For WebSockets, use `async for data in websocket.iter_text():` for cleaner disconnect handling. Security dependencies are supported on WebSockets in 0.144+.

Sources: bundled official skill `streaming.md`, https://github.com/Kludex/fastapi-tips#3-use-async-for-instead-of-while-true-on-websocket
