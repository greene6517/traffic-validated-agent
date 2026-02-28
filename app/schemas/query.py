from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

class QueryRequest(BaseModel):
    sql: str | None = Field(default=None, description="Raw SQL input (SELECT-only).")
    question: str | None = Field(default=None, description="Natural language question (NL -> SQL).")

    max_rows: int | None = Field(default=None, ge=1, le=2000, description="Max rows to return.")
    timeout_ms: int | None = Field(default=None, ge=100, le=120000, description="Statement timeout in ms (reserved).")

    return_plan: bool = Field(default=False, description="Include planner debug output in the response.")


class QueryResponse(BaseModel):
    validated_sql: str
    columns: list[str]
    rows: list[list]
    truncated: bool
    execution_ms: int
    limit_applied: bool
    limit_value: int | None

    # Planner info (optional)
    planner_used: bool = False
    planner_model: str | None = None
    planner_notes: str | None = None
    planner_raw: dict | None = None
    answer: Optional[str] = None