from typing import Annotated

from fastapi import Depends, Path

from app.db import SessionDep
from app.items import service
from app.items.models import Item


def valid_item_id(item_id: Annotated[int, Path(ge=1)], session: SessionDep) -> Item:
    # Centralize existence validation in a dependency reused by GET/PATCH/DELETE (Item 20)
    return service.get_item(session, item_id)


ItemDep = Annotated[Item, Depends(valid_item_id)]
