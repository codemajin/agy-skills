from sqlmodel import Session, select

from app.exceptions import NotFoundError
from app.items.models import Item
from app.items.schemas import ItemCreate, ItemUpdate


class ItemNotFound(NotFoundError):
    detail = "Item not found"


def list_items(session: Session, *, offset: int, limit: int) -> list[Item]:
    return list(session.exec(select(Item).offset(offset).limit(limit)).all())


def get_item(session: Session, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise ItemNotFound()
    return item


def create_item(session: Session, data: ItemCreate) -> Item:
    item = Item.model_validate(data)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def update_item(session: Session, item: Item, data: ItemUpdate) -> Item:
    # Apply only fields explicitly provided by the client (Item 17)
    item.sqlmodel_update(data.model_dump(exclude_unset=True))
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def delete_item(session: Session, item: Item) -> None:
    session.delete(item)
    session.commit()
