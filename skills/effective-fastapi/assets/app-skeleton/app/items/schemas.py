from typing import Any

from pydantic import field_validator
from sqlmodel import Field, SQLModel

from app.items.models import ItemBase


class ItemCreate(ItemBase):
    """Input schema for creation. Excludes id and internal fields (Item 12)."""


class ItemPublic(ItemBase):
    """Public response schema. id is always present."""

    id: int


class ItemUpdate(SQLModel):
    """Input schema for partial updates. All fields are optional (Item 17)."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(
        default=None, max_length=1000
    )  # Nullable; null clears the field
    price: float | None = Field(default=None, gt=0)

    @field_validator("name", "price", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: Any) -> Any:
        # Omission means "leave unchanged"; explicit null means "clear". Reject null on NOT NULL columns
        # with 422 (otherwise DB constraint errors cause 500). Not called when omitted (default not validated).
        if value is None:
            raise ValueError("null is not allowed for this field")
        return value
