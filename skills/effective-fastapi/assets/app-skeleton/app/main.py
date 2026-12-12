from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypedDict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine
from starlette.middleware.body_limit import RequestBodyLimitMiddleware

from app.config import Settings, get_settings
from app.db import create_db_engine
from app.exceptions import register_exception_handlers
from app.items.router import router as items_router


class State(TypedDict):
    engine: Engine


def create_app(settings: Settings | None = None) -> FastAPI:
    # lifespan and middleware run outside DI, so dependency_overrides cannot replace their settings.
    # Accepting settings here lets tests construct isolated apps via create_app(Settings(...)) (Items 5, 47).
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[State]:
        # Create shared resources once at startup and close on shutdown; accessed via request.state.engine (Item 8)
        engine = create_db_engine(settings.database_url)
        try:
            yield {"engine": engine}
        finally:
            engine.dispose()

    app = FastAPI(title=settings.app_name, openapi_url=settings.openapi_url, lifespan=lifespan)
    # Ensure request-time SettingsDep returns the same settings instance
    app.dependency_overrides[get_settings] = lambda: settings

    # Middleware added later wraps outermost; add CORS last so it wraps error responses too (Item 31).
    # ASGI servers have no body-size limit; enforce here alongside reverse-proxy limits (Item 40).
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=settings.max_body_size)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    register_exception_handlers(app)
    app.include_router(items_router)
    return app


app = create_app()
