from sqlmodel import Field, SQLModel


class ItemBase(SQLModel):
    name: str = Field(min_length=1, max_length=100, index=True)
    description: str | None = Field(default=None, max_length=1000)
    price: float = Field(gt=0)


class Item(ItemBase, table=True):
    # Server/DB assigns id; never accept it from clients
    id: int | None = Field(default=None, primary_key=True)
