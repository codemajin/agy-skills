from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Base exception raised by the service layer; reusable outside HTTP contexts (Item 42)."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    detail: str = "Bad request"


class NotFoundError(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    detail = "Not found"


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    # Never expose internal exception messages or stack traces to clients (Item 43)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, domain_error_handler)
