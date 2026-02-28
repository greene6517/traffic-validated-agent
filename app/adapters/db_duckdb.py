import logging
import time
from dataclasses import dataclass
from typing import Any

import duckdb

from app.core.errors import ExecutionError


logger = logging.getLogger("app.executor")


@dataclass(frozen=True)
class QueryExecutionResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    execution_ms: int


class DuckDBExecutor:
    """
    DuckDB executor for read-only queries.
    Later we can add:
      - connection pool
      - statement timeouts via interrupt
      - result byte caps
    """

    def __init__(self, *, db_path: str, read_only: bool = True) -> None:
        self.db_path = db_path
        self.read_only = read_only

    def execute(self, sql: str, *, max_rows: int) -> QueryExecutionResult:
        if not isinstance(sql, str) or not sql.strip():
            raise ExecutionError(code="EMPTY_SQL", message="SQL must be a non-empty string.")

        max_rows = int(max_rows)
        if max_rows <= 0:
            raise ExecutionError(code="INVALID_MAX_ROWS", message="max_rows must be > 0.")

        start = time.perf_counter()
        try:
            con = duckdb.connect(self.db_path, read_only=self.read_only)
            try:
                cursor = con.execute(sql)
                cols = [d[0] for d in cursor.description] if cursor.description else []

                # Fetch max_rows + 1 to detect truncation
                data = cursor.fetchmany(max_rows + 1)
                truncated = len(data) > max_rows
                data = data[:max_rows]

                rows = [list(r) for r in data]
                elapsed_ms = int((time.perf_counter() - start) * 1000)

                logger.info("Query executed. rows=%d truncated=%s ms=%d", len(rows), truncated, elapsed_ms)
                return QueryExecutionResult(columns=cols, rows=rows, truncated=truncated, execution_ms=elapsed_ms)
            finally:
                con.close()
        except duckdb.Error as e:
            logger.exception("DuckDB execution failed.")
            raise ExecutionError(code="DUCKDB_ERROR", message=str(e)) from e
        except Exception as e:
            logger.exception("Execution failed.")
            raise ExecutionError(code="EXECUTION_FAILED", message=str(e)) from e