import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from app.adapters.llm_ollama import OllamaClient, OllamaChatMessage

logger = logging.getLogger("app.responder")


@dataclass(frozen=True)
class AnswerResult:
    answer: str
    raw: Dict[str, Any]


def _format_number(value: Any) -> Optional[str]:
    """
    Format numbers with thousands separators for Korean UI.
    """
    try:
        if isinstance(value, bool):
            return str(value)
        if isinstance(value, int):
            return f"{value:,}"
        if isinstance(value, float):
            # Keep it simple; you can customize later.
            return f"{value:,.4g}"
    except Exception:
        return None
    return None


def _build_facts(question: str, validated_sql: str, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> Dict[str, Any]:
    """
    Build "facts" so the LLM does not need to guess formatting or units.
    """
    facts: Dict[str, Any] = {
        "question": question,
        "validated_sql": validated_sql,
        "shape": {"rows": len(rows), "cols": len(columns)},
        "scalar": None,
        "unit_hint": None,
    }

    # Scalar result: 1x1
    if len(rows) == 1 and len(columns) == 1 and len(rows[0]) == 1:
        v = rows[0][0]
        formatted = _format_number(v) or (None if v is None else str(v))
        facts["scalar"] = {
            "column": columns[0],
            "value": v,
            "formatted": formatted,
        }

        sql_lower = (validated_sql or "").lower()
        col_lower = (columns[0] or "").lower()

        # Best-effort unit hint for counts.
        if "count(" in sql_lower or "count(*)" in sql_lower or "건수" in col_lower or "total" in col_lower:
            facts["unit_hint"] = "건"

    return facts


def _preview_rows(columns: Sequence[str], rows: Sequence[Sequence[Any]], max_rows: int = 10) -> str:
    """
    Produce a compact text preview of result rows for the LLM.
    """
    head_rows = list(rows[: max_rows])
    payload = {
        "columns": list(columns),
        "rows": [[(None if v is None else str(v)) for v in r] for r in head_rows],
        "truncated_preview": len(rows) > len(head_rows),
    }
    return json.dumps(payload, ensure_ascii=False)


class AnswerResponder:
    """
    Takes (question + validated_sql + result rows) and generates a user-facing answer.
    Uses JSON-mode to avoid free-form hallucination.
    """

    def __init__(
        self,
        *,
        ollama: OllamaClient,
        temperature: float = 0.1,
        prompt_dir: str = "app/resources/prompts",
    ) -> None:
        self.ollama = ollama
        self.temperature = float(temperature)

        # Resolve prompts reliably (avoid Windows cwd issues).
        app_dir = Path(__file__).resolve().parents[1]  # .../app
        pdir = app_dir / "resources" / "prompts"
        if prompt_dir:
            # If caller passes a relative dir, keep it rooted at repo cwd; otherwise ignore.
            pdir = Path(prompt_dir)

        self.system_prompt = self._load_text_must_exist(pdir / "responder_system.txt")
        self.user_prompt_tmpl = self._load_text_must_exist(pdir / "responder_user.txt")

        logger.info("Responder prompts loaded. dir=%s", str(pdir))

    def respond(
        self,
        *,
        question: str,
        validated_sql: str,
        columns: List[str],
        rows: List[List[Any]],
    ) -> AnswerResult:
        if not isinstance(question, str) or not question.strip():
            # If no question, we can still provide a generic response without LLM.
            generic = f"Query executed successfully. Returned {len(rows)} row(s)."
            return AnswerResult(answer=generic, raw={"answer": generic})

        facts = _build_facts(question, validated_sql, columns, rows)
        rows_preview = _preview_rows(columns, rows, max_rows=10)

        user_prompt = self.user_prompt_tmpl.format(
            question=question.strip(),
            validated_sql=validated_sql,
            columns=json.dumps(columns, ensure_ascii=False),
            rows=rows_preview,
            facts_json=json.dumps(facts, ensure_ascii=False),
        )

        json_schema = {
            "type": "object",
            "properties": {"answer": {"type": "string"}},
            "required": ["answer"],
            "additionalProperties": False,
        }

        messages = [
            OllamaChatMessage(role="system", content=self.system_prompt),
            OllamaChatMessage(role="user", content=user_prompt),
        ]

        obj = self.ollama.chat_json(messages=messages, json_schema=json_schema, temperature=self.temperature)

        answer = obj.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("Responder returned an empty answer.")

        return AnswerResult(answer=answer.strip(), raw=obj)

    def _load_text_must_exist(self, path: Path) -> str:
        if not path.exists():
            raise FileNotFoundError(f"Responder prompt file not found: {path} (cwd={Path.cwd()})")
        return path.read_text(encoding="utf-8")