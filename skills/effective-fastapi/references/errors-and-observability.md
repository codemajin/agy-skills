# Chapter 8: Error Handling and Observability (Items 42–44)

Choosing an error response format (such as RFC 9457 Problem Details) belongs to the `web-api-design` skill. This chapter covers FastAPI implementation patterns.

## Item 42: Raise domain exceptions and translate them to HTTP in exception handlers

Have the service layer raise HTTP-agnostic domain exceptions and translate them in FastAPI exception handlers. This keeps services reusable from CLIs and batch jobs while centralizing status-code mapping.
```python
class DomainError(Exception):
    status_code = 400
    detail = "Bad request"


class PostNotFound(DomainError):
    status_code = 404
    detail = "Post not found"


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.add_exception_handler(DomainError, domain_error_handler)
```
- Raise `HTTPException` imported from `fastapi`, but register custom handlers on `starlette.exceptions.HTTPException` so Starlette-originated errors (such as 404 Not Found) are also caught (`FA018`).
- If you only want to add logging around default responses, delegate to `fastapi.exception_handlers.http_exception_handler` or `request_validation_exception_handler`.
- Raising `HTTPException` directly in dependencies or path operations for simple 404/403 cases is fine.
- Never swallow exceptions inside `yield` dependencies (Item 22).

Sources: https://fastapi.tiangolo.com/tutorial/handling-errors/, https://github.com/zhanymkanov/fastapi-best-practices#project-structure

## Item 43: Never leak internal details in error responses

- When overriding the `RequestValidationError` handler, returning `str(exc)` directly leaks file paths and line numbers. Extract `loc`, `msg`, and `type` from `exc.errors()` instead.
- Return a generic `500` message for unhandled exceptions and record details in logs and traces. Never run with `debug=True` in production.
- `ValueError` messages from Pydantic validators are returned to clients—never include internal values or SQL strings in them.
- Since 0.151, validation error `input` fields exclude injected default values.

Source: https://fastapi.tiangolo.com/tutorial/handling-errors/

## Item 44: Use native OpenTelemetry instrumentation

Starting in 0.142, FastAPI natively emits HTTP request traces, metrics, and logs. Starting in 0.143, exporter auto-configuration is opt-in:
```bash
export FASTAPI_OTEL_AUTO_CONFIGURE=true
export OTEL_SERVICE_NAME=my-api
export OTEL_EXPORTER_OTLP_ENDPOINT=https://collector.example.com   # appends /v1/traces, etc.
export OTEL_EXPORTER_OTLP_HEADERS="api-key=..."                    # when auth is required (load from secret manager)
```
```python
app = FastAPI(
    telemetry={
        "exclude": lambda scope: scope["path"] in {"/health", "/ready"},  # exclude health checks
        "operation_spans": True,  # spans for dependencies, endpoints, serialization, background tasks
    }
)
```
- `fastapi[standard]` includes the OTel SDK and OTLP/HTTP exporter; with bare `fastapi`, install `fastapi[opentelemetry]`.
- If another tool (such as `opentelemetry-instrument`) already configures OTel, do not enable auto-configuration (to avoid duplicate export)—FastAPI automatically reuses the configured provider.
- Unhandled exception logs include stack traces that may contain sensitive data; mask via a log processor or set `telemetry={"logs": False}`. Validation failures are logged as warnings without raw input values.
- Background tasks are attached to the same trace but execute after the response span, so they do not inflate response latency metrics.

Sources: https://fastapi.tiangolo.com/advanced/opentelemetry/, release notes 0.142/0.143
