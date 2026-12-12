from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, ConfigDict, Field

from app.db import SessionDep
from app.items import service
from app.items.dependencies import ItemDep
from app.items.schemas import ItemCreate, ItemPublic, ItemUpdate

# Define prefix, tags, and shared responses on APIRouter (Item 6)
router = APIRouter(prefix="/items", tags=["items"], responses={404: {"description": "Not found"}})


class Pagination(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offset: int = Field(0, ge=0)
    limit: int = Field(20, ge=1, le=100)


# Use def because SQLModel is synchronous; FastAPI runs it in the threadpool (Item 26).
# Specify response_model because we return table models whose public schema differs (Item 11).
@router.get("/", response_model=list[ItemPublic])
def list_items(session: SessionDep, page: Annotated[Pagination, Query()]) -> Any:
    return service.list_items(session, offset=page.offset, limit=page.limit)


@router.post("/", response_model=ItemPublic, status_code=status.HTTP_201_CREATED)
def create_item(data: ItemCreate, session: SessionDep) -> Any:
    return service.create_item(session, data)


# item_id is consumed by ItemDep (valid_item_id); Ruff FAST003 does not trace dependencies
@router.get("/{item_id}", response_model=ItemPublic)  # noqa: FAST003
def read_item(item: ItemDep) -> Any:
    return item


@router.patch("/{item_id}", response_model=ItemPublic)  # noqa: FAST003
def update_item(item: ItemDep, data: ItemUpdate, session: SessionDep) -> Any:
    return service.update_item(session, item, data)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)  # noqa: FAST003
def delete_item(item: ItemDep, session: SessionDep) -> None:
    service.delete_item(session, item)
