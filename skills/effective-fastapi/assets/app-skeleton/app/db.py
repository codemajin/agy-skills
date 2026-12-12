from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine


def create_db_engine(url: str) -> Engine:
    # SQLite requires check_same_thread=False because a single request can span multiple threads
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


def get_session(request: Request) -> Iterator[Session]:
    # Retrieve engine from lifespan state (Item 8); one session per request (Item 33)
    with Session(request.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


if __name__ == "__main__":
    # Local development helper only; manage production schema changes with migrations (Item 35)
    from app.config import get_settings
    from app.items import models  # noqa: F401  Register table definitions

    SQLModel.metadata.create_all(create_db_engine(get_settings().database_url))
