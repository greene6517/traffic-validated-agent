import logging
from typing import List

import duckdb

from app.schemas.schema import ColumnInfo

logger = logging.getLogger("app.schema_loader")


class SchemaLoader:
    """
    Loads schema from DuckDB on demand.
    This avoids caching complexity in early stages.
    """

    def __init__(self, *, db_path: str, table_name: str) -> None:
        self.db_path = db_path
        self.table_name = table_name

    def load_columns(self) -> List[ColumnInfo]:
        logger.info("Loading schema. table=%s", self.table_name)
        con = duckdb.connect(self.db_path, read_only=True)
        try:
            rows = con.execute(f"PRAGMA table_info('{self.table_name}')").fetchall()
            cols: List[ColumnInfo] = []
            for _, name, coltype, notnull, _dflt, pk in rows:
                cols.append(
                    ColumnInfo(
                        name=str(name),
                        type=str(coltype),
                        not_null=bool(notnull),
                        primary_key=bool(pk),
                    )
                )
            return cols
        finally:
            con.close()