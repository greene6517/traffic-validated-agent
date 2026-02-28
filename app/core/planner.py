import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.adapters.llm_ollama import OllamaClient, OllamaChatMessage
from app.schemas.schema import ColumnInfo

logger = logging.getLogger("app.planner")


@dataclass(frozen=True)
class PlanResult:
    sql: str
    notes: str | None
    raw_plan: Dict[str, Any]


class NL2SQLPlanner:
    """
    NL -> SQL planner.
    - Uses schema and optional data dictionary to generate a DuckDB SQL query.
    - Does NOT execute anything.
    - Validation is handled by SQLValidator later.
    """

    def __init__(
        self,
        *,
        ollama: OllamaClient,
        table_name: str,
        max_limit: int,
        dictionary_path: Optional[str],
        temperature: float,
    ) -> None:
        self.ollama = ollama
        self.table_name = table_name
        self.max_limit = int(max_limit)
        self.temperature = float(temperature)
        self.dictionary_path = dictionary_path

        self._system_prompt = self._load_text("app/resources/prompts/planner_system.txt")
        self._user_prompt_tmpl = self._load_text("app/resources/prompts/planner_user.txt")

    def plan(self, *, question: str, columns: List[ColumnInfo]) -> PlanResult:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string.")

        schema_text = self._render_schema(columns)
        dictionary_text = self._load_dictionary_text()

        user_prompt = self._user_prompt_tmpl.format(
            question=question.strip(),
            table_name=self.table_name,
            schema=schema_text,
            data_dictionary=dictionary_text,
            max_limit=self.max_limit,
        )

        json_schema = {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "notes": {"type": "string"},
            },
            "required": ["sql"],
            "additionalProperties": False,
        }

        messages = [
            OllamaChatMessage(role="system", content=self._system_prompt),
            OllamaChatMessage(role="user", content=user_prompt),
        ]

        plan_obj = self.ollama.chat_json(messages=messages, json_schema=json_schema, temperature=self.temperature)

        sql = plan_obj.get("sql")
        notes = plan_obj.get("notes")

        if not isinstance(sql, str) or not sql.strip():
            raise RuntimeError("Planner returned an empty or invalid SQL.")

        logger.info("Planner produced SQL. length=%d", len(sql))
        return PlanResult(sql=sql.strip(), notes=str(notes) if notes is not None else None, raw_plan=plan_obj)

    def _render_schema(self, columns: List[ColumnInfo]) -> str:
        lines = [f"Table: {self.table_name}", "Columns:"]
        for c in columns:
            lines.append(f"- {c.name} ({c.type})")
        return "\n".join(lines)

    def _load_dictionary_text(self) -> str:
        if not self.dictionary_path:
            return ""
        p = Path(self.dictionary_path)
        if not p.exists():
            return ""
        try:
            return p.read_text(encoding="utf-8")
        except Exception:
            return ""

    def _load_text(self, rel_path: str) -> str:
        p = Path(rel_path)
        if not p.exists():
            logger.warning("Prompt file not found. path=%s", rel_path)
            return "You are a helpful assistant."
        return p.read_text(encoding="utf-8")