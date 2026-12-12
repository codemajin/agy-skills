from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

# If you add required fields without defaults to Settings (e.g., a JWT secret),
# `app = create_app()` at import time in app.main will require those env vars.
# Set test defaults here before importing app, e.g.:
#   os.environ.setdefault("JWT_SECRET", "t" * 32)
from app.config import Settings
from app.db import get_session
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    # Isolated test settings independent of .env or host env vars. If you add required secrets
    # (e.g., JWT key), pass a >=32-byte test value here to avoid PyJWT's InsecureKeyLengthWarning.
    return Settings(_env_file=None, database_url="sqlite://", max_body_size=1024 * 1024)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    # Build a fresh app per test so dependency_overrides never leak across tests (Item 47)
    return create_app(settings)


@pytest.fixture
def session() -> Iterator[Session]:
    # Fresh in-memory DB per test; StaticPool shares the same connection across threads
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(app: FastAPI, session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: session
    # Use `with` so lifespan startup/shutdown runs (Item 45)
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
