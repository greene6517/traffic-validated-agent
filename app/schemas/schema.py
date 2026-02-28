from pydantic import BaseModel


class ColumnInfo(BaseModel):
    name: str
    type: str
    not_null: bool
    primary_key: bool


class SchemaResponse(BaseModel):
    table_name: str
    columns: list[ColumnInfo]